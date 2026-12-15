/* LAN NOC v4.0 — Smart Network Health Advisor & Attack Surface Grade,
 * Executive NOC Report, UPS/Power Outage Simulator, Split-DNS Studio,
 * Visual CIDR/VLAN Planner, Planned Maintenance Windows, MSP Asset Register,
 * and Self-Healing Automation Rules.
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const trMsg = (s) => (window.LanMapI18n?.translateMsg?.(String(s || "")) || String(s || ""));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function adminHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      const tok = (sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1"));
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

  function ensureCardVisibility(card) {
    if (!card) return;
    let cur = "hub";
    try { cur = localStorage.getItem("lanmap_settings_subtab_v1") || "hub"; } catch (_) {}
    if (cur !== "all" && cur !== card.dataset.v26Cat) card.classList.add("hidden");
  }

  let _advData = null;
  let _maintList = [];
  let _assetsData = null;
  let _healRules = [];

  function trAdvCat(cat) {
    const map = {
      "Security": ["v40CatSec", "Security"],
      "Availability": ["v40CatAvail", "Availability"],
      "Attack Surface": ["v40CatAttack", "Attack Surface"],
      "Resilience (SPOF)": ["v40CatSpof", "Resilience (SPOF)"],
      "IPAM": ["v40CatIpam", "IPAM"],
    };
    const p = map[cat];
    return p ? t(p[0], p[1]) : cat;
  }

  function trAdvTitle(title) {
    let s = String(title || "");
    const rules = [
      [/^Duplicate IP conflict:\s*/i, `${t("v40FindDupIp", "Duplicate IP conflict")}: `],
      [/^Potential SPOF:\s*/i, `${t("v40FindSpof", "Potential SPOF")}: `],
      [/^Unapproved device:\s*/i, `${t("v40FindUnapp", "Unapproved device")}: `],
      [/^Critical device offline:\s*/i, `${t("v40FindCritOff", "Critical device offline")}: `],
      [/^Risky port\s+/i, `${t("v40FindRiskyPort", "Risky port")} `],
    ];
    for (const [rx, rep] of rules) {
      if (rx.test(s)) { s = s.replace(rx, rep); break; }
    }
    s = s.replace(/\((\d+)\s+links\)/i, `($1 ${t("v40FindLinks", "links")})`);
    return s;
  }

  // ── 1, 3, 5, 6. Smart Health Advisor + Attack Surface + Exec Report + Power Sim (Audit) ─
  function renderAdvisorCard(d) {
    const grid = document.getElementById("audit-grid") || document.getElementById("stats-grid");
    if (!grid) return;
    let card = document.getElementById("v40-advisor-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v40-advisor-card";
      card.className = "stats-chart-card";
      grid.appendChild(card);
    }
    const score = d?.score ?? 100;
    const grade = d?.grade || "A+";
    const gCol = score >= 85 ? "#22c55e" : score >= 65 ? "#f59e0b" : "#ef4444";
    const finds = (d?.findings || []).slice(0, 8).map((f) => {
      const sc = f.severity === "high" ? "#ef4444" : f.severity === "warn" ? "#f59e0b" : "#38bdf8";
      return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:4px 0;border-bottom:1px solid var(--border);font-size:11.5px">
        <span style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">
          <span class="badge" style="color:${sc};border-color:${sc};font-size:10px">${esc(trAdvCat(f.category))}</span>
          <b>${esc(trAdvTitle(f.title))}</b>
        </span>
        ${f.nodeId ? `<button type="button" class="btn xs v40-jump" data-nid="${esc(f.nodeId)}">🎯</button>` : ""}
      </div>`;
    }).join("");
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h3>🧠 ${esc(t("v40AdvisorTitle", "Smart Health Advisor & Attack Surface"))}</h3>
          <span class="badge" style="color:${gCol};border-color:${gCol};font-weight:700">${esc(grade)} (${score}/100)</span>
        </div>
        <div style="display:flex;gap:5px;flex-wrap:wrap">
          <button type="button" class="btn xs" id="v40-power-sim-btn">⚡ ${esc(t("v40PowerSimBtn", "Power Sim"))}</button>
          <a href="/api/v40/exec-report" target="_blank" rel="noopener" class="btn xs primary" style="text-decoration:none">📄 ${esc(t("v40ExecRepBtn", "Exec Report"))}</a>
          <button type="button" class="btn xs" id="v40-open-rep-center" title="${esc(t("v43RepCenterTitle", "Unified Report & Export Center"))}">⚙️</button>
        </div>
      </div>
      ${finds || `<div class="hint">✅ ${esc(t("v40AdvisorClean", "No critical security, SPOF, or availability findings!"))}</div>`}
    `;
    card.querySelector("#v40-power-sim-btn")?.addEventListener("click", openPowerSimModal);
    card.querySelector("#v40-open-rep-center")?.addEventListener("click", () => {
      document.getElementById("tab-settings")?.click();
      setTimeout(() => {
        window._openSettingsCategory?.("backups");
        setTimeout(() => document.getElementById("v43-report-center")?.scrollIntoView({ behavior: "smooth", block: "center" }), 180);
      }, 80);
    });
    card.querySelectorAll(".v40-jump").forEach((b) => {
      b.addEventListener("click", () => {
        document.getElementById("tab-map")?.click();
        setTimeout(() => { window.selectNodeById?.(b.dataset.nid) || window.LanMapApp?.focusNode?.(b.dataset.nid); }, 80);
      });
    });
  }

  async function openPowerSimModal() {
    let modal = document.getElementById("v40-power-modal");
    if (!modal) {
      modal = document.createElement("div");
      modal.id = "v40-power-modal";
      modal.className = "modal-backdrop";
      document.body.appendChild(modal);
      modal.addEventListener("click", (e) => { if (e.target === modal) modal.classList.remove("open"); });
    }
    const runSim = async (wh) => {
      const d = await fetchJson(`/api/v40/power-sim?wh=${encodeURIComponent(wh)}`);
      modal.innerHTML = `
        <div class="modal-card" style="max-width:520px;width:94%">
          <div class="modal-head">
            <h3>⚡ ${esc(t("v40PowerSimTitle", "UPS / Power Outage Simulator"))}</h3>
            <button type="button" class="btn xs" id="v40-pm-close">✕</button>
          </div>
          <div style="padding:14px;display:flex;flex-direction:column;gap:10px">
            <div class="v24-row">
              <span class="hint">${esc(t("v40UpsCapLbl", "UPS Battery Capacity (Wh):"))}</span>
              <input id="v40-pm-wh" type="number" min="50" max="20000" value="${esc(d.batteryWh)}" style="width:95px" />
              <button type="button" class="btn xs primary" id="v40-pm-run">⚡ ${esc(t("v40PowerSimRun", "Simulate"))}</button>
            </div>
            <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:8px;text-align:center">
              <div style="padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--surface,var(--panel-2))"><div class="hint">${esc(t("v40UpsLoadLbl", "UPS Load"))}</div><b>${d.protectedLoadW} W</b></div>
              <div style="padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--surface,var(--panel-2))"><div class="hint">${esc(t("v40UpsRtLbl", "Est. Runtime"))}</div><b style="color:#22c55e">${d.estRuntimeMin} min</b></div>
              <div style="padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--surface,var(--panel-2))"><div class="hint">${esc(t("v40UpsSurvLbl", "Survives / Dark"))}</div><b>${d.protectedCount} / ${d.unprotectedCount}</b></div>
            </div>
            <div class="hint">🟢 <b>${esc(t("v40UpsStaysOn", "Stays Online (UPS)"))}:</b> ${(d.protected || []).slice(0, 12).map((x) => `${esc(x.label)} (${x.watts}W)`).join(", ") || "—"}</div>
            <div class="hint">⚫ <b>${esc(t("v40UpsGoesDark", "Goes Dark"))}:</b> ${(d.unprotected || []).slice(0, 12).map((x) => esc(x.label)).join(", ") || "—"}</div>
          </div>
        </div>
      `;
      modal.querySelector("#v40-pm-close")?.addEventListener("click", () => modal.classList.remove("open"));
      modal.querySelector("#v40-pm-run")?.addEventListener("click", () => runSim(Number(modal.querySelector("#v40-pm-wh")?.value || 450)));
      modal.classList.add("open");
    };
    try { await runSim(450); } catch (_) {}
  }

  // ── 7. Split-DNS & Resolver Diagnostics Studio (Stats Card) ───────────────
  function mountDnsStudioCard() {
    const grid = document.getElementById("audit-grid") || document.getElementById("stats-grid");
    if (!grid) return;
    let card = document.getElementById("v40-dns-studio-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v40-dns-studio-card";
      card.className = "stats-chart-card";
      grid.appendChild(card);
    }
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>🔎 ${esc(t("v40DnsTitle", "Split-DNS & Resolver Diagnostics"))}</h3>
      </div>
      <div class="v24-row">
        <input id="v40-dns-dom" type="text" placeholder="example.com or internal.lan" style="flex:1;min-width:160px" />
        <button type="button" class="btn xs primary" id="v40-dns-go">🔎 ${esc(t("v40DnsCheckBtn", "Compare"))}</button>
      </div>
      <div id="v40-dns-out" class="hint" style="margin-top:6px">${esc(t("v40DnsHint", "Compare Local DNS vs. 1.1.1.1 & 8.8.8.8 side-by-side to spot split-DNS or ad-blocker sinkholes."))}</div>
    `;
    const run = async () => {
      const dom = card.querySelector("#v40-dns-dom")?.value?.trim();
      const out = card.querySelector("#v40-dns-out");
      if (!dom || !out) return;
      out.textContent = t("v24Loading", "Loading…");
      try {
        const r = await fetchJson("/api/v40/dns-studio", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ domain: dom }) });
        const tags = [];
        if (r.sinkholed) tags.push(`<span class="badge warn">🛡️ Sinkholed</span>`);
        if (r.splitDns) tags.push(`<span class="badge ok">🔀 Split-DNS</span>`);
        out.innerHTML = `
          <div style="margin-bottom:4px">${tags.join(" ")}</div>
          <div style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
            <div><b>Local:</b> <code>${esc((r.local || []).join(", ") || "NXDOMAIN")}</code></div>
            <div><b>1.1.1.1:</b> <code>${esc((r.cloudflare || []).join(", ") || "NXDOMAIN")}</code></div>
            <div><b>8.8.8.8:</b> <code>${esc((r.google || []).join(", ") || "NXDOMAIN")}</code></div>
          </div>
        `;
      } catch (e) {
        out.textContent = "❌ " + trMsg(e.message);
      }
    };
    card.querySelector("#v40-dns-go")?.addEventListener("click", run);
    card.querySelector("#v40-dns-dom")?.addEventListener("keydown", (e) => { if (e.key === "Enter") run(); });
  }

  // ── 2. Visual CIDR / VLAN Subnet Planner (IPAM Tab) ───────────────────────
  function mountCidrPlannerCard() {
    const view = document.getElementById("ipam-view");
    if (!view) return;
    let card = document.getElementById("v40-cidr-planner-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v40-cidr-planner-card";
      card.className = "settings-card";
      card.style.cssText = "max-width:1240px;margin:14px auto 0;box-sizing:border-box";
      view.appendChild(card);
    }
    card.innerHTML = `
      <div class="settings-card-head">
        <h2>📐 ${esc(t("v40CidrTitle", "Visual CIDR / VLAN Subnet Planner"))}</h2>
      </div>
      <div class="v24-row">
        <input id="v40-cidr-net" type="text" placeholder="10.10.0.0/22" value="10.10.0.0/22" style="width:160px" />
        <select id="v40-cidr-pfx" style="width:110px">
          <option value="24" selected>/24 (254)</option>
          <option value="25">/25 (126)</option>
          <option value="26">/26 (62)</option>
          <option value="27">/27 (30)</option>
          <option value="28">/28 (14)</option>
        </select>
        <button type="button" class="btn xs primary" id="v40-cidr-go">📐 ${esc(t("v40CidrSplitBtn", "Split Subnets"))}</button>
      </div>
      <div id="v40-cidr-out" class="hint" style="margin-top:8px"></div>
    `;
    card.querySelector("#v40-cidr-go")?.addEventListener("click", async () => {
      const out = card.querySelector("#v40-cidr-out");
      if (!out) return;
      out.textContent = t("v24Loading", "Loading…");
      try {
        const r = await fetchJson("/api/v40/cidr/plan", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            supernet: card.querySelector("#v40-cidr-net")?.value?.trim() || "10.10.0.0/22",
            newPrefix: Number(card.querySelector("#v40-cidr-pfx")?.value || 24),
          }),
        });
        const rows = (r.subnets || []).map((s) =>
          `<tr><td>VLAN ${s.vlanSuggest}</td><td><code>${esc(s.cidr)}</code></td><td><code>${esc(s.gateway)}</code></td><td><code>${esc(s.dhcpRange)}</code></td><td>${s.usable}</td></tr>`
        ).join("");
        out.innerHTML = `<table class="v24-table"><thead><tr><th>VLAN</th><th>CIDR</th><th>Gateway</th><th>DHCP Pool</th><th>Hosts</th></tr></thead><tbody>${rows}</tbody></table>`;
      } catch (e) {
        out.textContent = "❌ " + trMsg(e.message);
      }
    });
  }

  // ── 4. Planned Maintenance Windows Card (Backups / Alerts Bubble) ─────────
  function mountMaintenanceCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v40-maint-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v40-maint-card";
      card.dataset.v26Cat = "backups";
      ensureCardVisibility(card);
      grid.appendChild(card);
    }
    const rows = (_maintList || []).map((w) => `
      <div style="display:flex;justify-content:space-between;align-items:center;padding:4px 8px;border:1px solid var(--border);border-radius:6px;font-size:11.5px">
        <span><b>${esc(w.target)}</b> · ${esc(w.reason)} <span class="hint">(${esc(w.start || "now")} → ${esc(w.end || "open")})</span></span>
        <button type="button" class="btn xs danger v40-m-del" data-id="${esc(w.id)}">✕</button>
      </div>
    `).join("");
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>🗓️ ${esc(t("v40MaintTitle", "Planned Maintenance Windows"))}</h2>
          <span class="badge ${_maintList.length ? "ok" : ""}">${_maintList.length} ${esc(t("v40MaintActiveLbl", "scheduled"))}</span>
        </div>
        <button type="button" class="btn xs primary" id="v40-m-add">＋ ${esc(t("v40MaintAddBtn", "Schedule"))}</button>
      </div>
      <p class="hint">${esc(t("v40MaintHint", "Schedule maintenance per device or room so planned reboots suppress outage webhooks and don't penalize 30-day SLA uptime."))}</p>
      <div class="v24-row">
        <input id="v40-m-tgt" type="text" placeholder="${esc(t("v40MaintTgtPh", "Device or Room name"))}" style="flex:1;min-width:140px" />
        <input id="v40-m-rsn" type="text" placeholder="${esc(t("v40MaintRsnPh", "Reason (e.g. Firmware upgrade)"))}" style="flex:1.2;min-width:160px" />
      </div>
      <div class="v24-row" style="margin-top:6px">
        <input id="v40-m-start" type="datetime-local" style="flex:1" />
        <input id="v40-m-end" type="datetime-local" style="flex:1" />
      </div>
      ${rows ? `<div style="margin-top:8px;display:flex;flex-direction:column;gap:4px">${rows}</div>` : ""}
    `;
    card.querySelector("#v40-m-add")?.addEventListener("click", async () => {
      try {
        const res = await fetchJson("/api/v40/maintenance", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            target: card.querySelector("#v40-m-tgt")?.value?.trim() || "",
            reason: card.querySelector("#v40-m-rsn")?.value?.trim() || "Planned maintenance",
            start: card.querySelector("#v40-m-start")?.value || "",
            end: card.querySelector("#v40-m-end")?.value || "",
          }),
        });
        _maintList = res.windows || [];
        mountMaintenanceCard();
      } catch (_) {}
    });
    card.querySelectorAll(".v40-m-del").forEach((b) => {
      b.addEventListener("click", async () => {
        const res = await fetchJson("/api/v40/maintenance/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) });
        _maintList = res.windows || [];
        mountMaintenanceCard();
      });
    });
  }

  // ── 8. MSP Hardware Asset Register Card (Servers Bubble) ──────────────────
  function mountAssetsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v40-assets-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v40-assets-card";
      card.dataset.v26Cat = "rmm";
      ensureCardVisibility(card);
      grid.appendChild(card);
    }
    const list = _assetsData?.assets || [];
    const totalCost = _assetsData?.totalCost || 0;
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>📋 ${esc(t("v40AssetsTitle", "MSP Hardware Asset Register"))}</h2>
          <span class="badge ${totalCost > 0 ? "ok" : ""}">€${totalCost.toFixed(0)}</span>
        </div>
        <div style="display:flex;gap:6px">
          <a href="/api/v40/assets.csv" class="btn xs" style="text-decoration:none">⬇ Assets CSV</a>
          <button type="button" class="btn xs primary" id="v40-as-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      </div>
      <p class="hint">${esc(t("v40AssetsHint", "Track serial numbers, purchase dates, warranty end dates, and replacement cost per device with 1-click CSV export."))}</p>
      <div class="v24-row">
        <select id="v40-as-node" style="flex:1.2;min-width:160px">
          ${list.map((a) => `<option value="${esc(a.id)}">${esc(a.label)}${a.serial ? ` (${esc(a.serial)})` : ""}</option>`).join("")}
        </select>
        <input id="v40-as-ser" type="text" placeholder="${esc(t("v40AssetsSerPh", "Serial Number"))}" style="flex:1;min-width:130px" />
        <input id="v40-as-cost" type="number" min="0" step="1" placeholder="EUR" style="width:88px" />
      </div>
      <div class="v24-row" style="margin-top:6px">
        <input id="v40-as-pdate" type="date" title="Purchase Date" style="flex:1" />
        <input id="v40-as-wdate" type="date" title="Warranty End" style="flex:1" />
      </div>
      <div class="hint" id="v40-as-msg" style="margin-top:6px"></div>
    `;
    const fillSelected = () => {
      const nid = card.querySelector("#v40-as-node")?.value;
      const a = list.find((x) => x.id === nid);
      if (!a) return;
      card.querySelector("#v40-as-ser").value = a.serial || "";
      card.querySelector("#v40-as-cost").value = a.cost || "";
      card.querySelector("#v40-as-pdate").value = a.purchaseDate || "";
      card.querySelector("#v40-as-wdate").value = a.warrantyEnd || "";
    };
    card.querySelector("#v40-as-node")?.addEventListener("change", fillSelected);
    fillSelected();
    card.querySelector("#v40-as-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v40-as-msg");
      try {
        await fetchJson("/api/v40/assets/save", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            nodeId: card.querySelector("#v40-as-node")?.value,
            serial: card.querySelector("#v40-as-ser")?.value?.trim() || "",
            cost: Number(card.querySelector("#v40-as-cost")?.value || 0),
            purchaseDate: card.querySelector("#v40-as-pdate")?.value || "",
            warrantyEnd: card.querySelector("#v40-as-wdate")?.value || "",
          }),
        });
        _assetsData = await fetchJson("/api/v40/assets");
        mountAssetsCard();
        const m2 = document.querySelector("#settings-v40-assets-card #v40-as-msg");
        if (m2) m2.textContent = t("v24SavedOk", "✓ Saved.");
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });
  }

  // ── 9. Self-Healing Automation Rules Card (Automation Bubble) ─────────────
  function mountSelfHealCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v40-selfheal-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v40-selfheal-card";
      card.dataset.v26Cat = "automation";
      ensureCardVisibility(card);
      grid.appendChild(card);
    }
    const activeCnt = (_healRules || []).filter((r) => r.enabled).length;
    const rows = (_healRules || []).map((r) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 8px;border:1px solid var(--border);border-radius:6px;font-size:11.5px">
        <span>If <b>${esc(r.target)}</b> offline &gt; ${r.offlineMin}m → <code>${esc(r.action)}</code> ${esc(r.actionTarget || "")}${r.lastRun ? ` <span class="hint">(${esc((window.LanMapI18n?.formatTs?.(r.lastRun) ?? r.lastRun.slice(0, 16).replace("T", " ")))})</span>` : ""}</span>
        <span style="display:flex;gap:4px">
          <button type="button" class="btn xs v40-sh-run" data-id="${esc(r.id)}" title="Run / Test now">▶</button>
          <button type="button" class="btn xs danger v40-sh-del" data-id="${esc(r.id)}">✕</button>
        </span>
      </div>
    `).join("");
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>🤖 ${esc(t("v40HealTitle", "Self-Healing Automation Rules"))}</h2>
          <span class="badge ${activeCnt > 0 ? "ok" : ""}">${activeCnt} ${esc(t("v37TotpOn", "Enabled"))}</span>
        </div>
        <button type="button" class="btn xs primary" id="v40-sh-add">＋ ${esc(t("v40HealAddBtn", "Add Rule"))}</button>
      </div>
      <p class="hint">${esc(t("v40HealHint", "Automatically recover offline devices via Ansible Playbook, Semaphore/AWX template, Smart Plug power-cycle, Docker restart, Proxmox VM reboot, or routed alert."))}</p>
      <div class="v24-row">
        <input id="v40-sh-tgt" type="text" placeholder="${esc(t("v40HealTgtPh", "Monitored device (e.g. Fiber ONT)"))}" style="flex:1.1;min-width:150px" />
        <input id="v40-sh-min" type="number" min="1" max="120" value="2" title="Minutes offline" style="width:66px" />
        <select id="v40-sh-act" style="width:195px">
          <option value="ansible_playbook">📜 Ansible Playbook</option>
          <option value="ansible_semaphore">🚀 Semaphore / AWX Template</option>
          <option value="power_cycle">🔌 Smart Plug Cycle</option>
          <option value="docker_restart">🐳 Docker Restart</option>
          <option value="proxmox_reboot">🖥️ Proxmox Reboot</option>
          <option value="alert">📣 Routed Alert</option>
        </select>
        <input id="v40-sh-atgt" type="text" placeholder="${esc(t("v40HealActTgtPh", "Playbook.yml / Template ID / Plug / Container"))}" style="flex:1;min-width:150px" />
      </div>
      ${rows ? `<div style="margin-top:8px;display:flex;flex-direction:column;gap:4px">${rows}</div>` : ""}
      <div class="hint" id="v40-sh-msg" style="margin-top:6px"></div>
    `;
    card.querySelector("#v40-sh-add")?.addEventListener("click", async () => {
      try {
        const res = await fetchJson("/api/v40/self-heal", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            target: card.querySelector("#v40-sh-tgt")?.value?.trim() || "",
            offlineMin: Number(card.querySelector("#v40-sh-min")?.value || 2),
            action: card.querySelector("#v40-sh-act")?.value || "ansible_playbook",
            actionTarget: card.querySelector("#v40-sh-atgt")?.value?.trim() || "",
          }),
        });
        _healRules = res.rules || [];
        mountSelfHealCard();
      } catch (e) {
        const m = card.querySelector("#v40-sh-msg");
        if (m) m.textContent = "❌ " + trMsg(e.message);
      }
    });
    card.querySelectorAll(".v40-sh-run").forEach((b) => {
      b.addEventListener("click", async () => {
        const m = card.querySelector("#v40-sh-msg");
        if (m) m.textContent = t("v24Loading", "Loading…");
        try {
          const res = await fetchJson("/api/v40/self-heal/run", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) });
          _healRules = res.rules || _healRules;
          mountSelfHealCard();
          const m2 = document.querySelector("#settings-v40-selfheal-card #v40-sh-msg");
          if (m2) m2.textContent = "✅ " + (res.message || "Triggered");
        } catch (e) {
          if (m) m.textContent = "❌ " + trMsg(e.message);
        }
      });
    });
    card.querySelectorAll(".v40-sh-del").forEach((b) => {
      b.addEventListener("click", async () => {
        const res = await fetchJson("/api/v40/self-heal/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) });
        _healRules = res.rules || [];
        mountSelfHealCard();
      });
    });
  }

  async function refreshAdvisor() {
    try {
      _advData = await fetchJson("/api/v40/advisor");
      renderAdvisorCard(_advData);
    } catch (_) {}
  }

  async function loadSettingsCards() {
    try {
      const [m, a, h] = await Promise.all([
        fetchJson("/api/v40/maintenance"),
        fetchJson("/api/v40/assets"),
        fetchJson("/api/v40/self-heal"),
      ]);
      _maintList = m.windows || [];
      _assetsData = a || {};
      _healRules = h.rules || [];
      mountMaintenanceCard();
      mountAssetsCard();
      mountSelfHealCard();
    } catch (_) {}
  }

  function refreshLanguage() {
    if (_advData) renderAdvisorCard(_advData);
    mountDnsStudioCard();
    mountCidrPlannerCard();
    mountMaintenanceCard();
    mountAssetsCard();
    mountSelfHealCard();
  }

  window.LanMapV40 = { refreshLanguage, refreshAdvisor, openPowerSimModal };

  function boot() {
    refreshAdvisor();
    mountDnsStudioCard();
    loadSettingsCards();
    document.getElementById("tab-stats")?.addEventListener("click", () => { refreshAdvisor(); mountDnsStudioCard(); });
    document.getElementById("tab-ipam")?.addEventListener("click", mountCidrPlannerCard);
    document.getElementById("tab-settings")?.addEventListener("click", loadSettingsCards);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
