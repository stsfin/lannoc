/* LAN NOC v3.9.0 — LLDP/CDP Auto-Wiring, Standalone /status Page + Uptime Kuma,
 * Oxidized-Lite Config Diff Viewer, BGP/OSPF & Multi-Cloud Tunnel Overlay,
 * and Interactive Patch-Panel & QR Cable Label Matrix.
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

  let _spCfg = null;
  let _kumaData = null;
  let _routingData = null;
  let _diffData = null;
  let _updInfo = null;
  let _updCfg = null;
  let _matrixRows = [];
  let _matrixPage = 1;
  let _matrixFilter = "";

  function ensureCardVisibility(card) {
    if (!card) return;
    let cur = "hub";
    try { cur = localStorage.getItem("lanmap_settings_subtab_v1") || "hub"; } catch (_) {}
    if (cur !== "all" && cur !== card.dataset.v26Cat) {
      card.classList.add("hidden");
    }
  }

  // ── 1. LLDP / CDP Auto-Wiring Card (Discovery Bubble) ─────────────────────
  function mountLldpCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v39-lldp-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v39-lldp-card";
      card.dataset.v26Cat = "discovery";
      ensureCardVisibility(card);
      grid.appendChild(card);
    }
    card.innerHTML = `
      <div class="settings-card-head">
        <h2>🔗 ${esc(t("v39LldpTitle", "LLDP / CDP Physical Link Discovery"))}</h2>
        <button type="button" class="btn xs primary" id="v39-lldp-scan">🔎 ${esc(t("v39LldpScanBtn", "Discover Links"))}</button>
      </div>
      <p class="hint">${esc(t("v39LldpHint", "Walk SNMP LLDP-MIB / CDP neighbor tables on your switches and routers to discover physical switch-to-switch and switch-to-AP links, then review and apply them in 1 click."))}</p>
      <div id="v39-lldp-results" class="hint" style="margin-top:6px"></div>
    `;
    card.querySelector("#v39-lldp-scan")?.addEventListener("click", async () => {
      const out = card.querySelector("#v39-lldp-results");
      if (out) out.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v39/lldp/discover");
        const links = res.links || [];
        if (!links.length) {
          if (out) out.textContent = `✓ ${t("v39LldpNone", "Probed switches — no new unwired LLDP/CDP links found.")} (${res.probedSwitches || 0})`;
          return;
        }
        const rows = links.map((l, idx) => `
          <label class="chk" style="padding:4px 8px;border:1px solid var(--border);border-radius:6px;display:flex;justify-content:space-between">
            <span style="display:inline-flex;align-items:center;gap:8px">
              <input type="checkbox" class="v39-lldp-chk" data-idx="${idx}" ${l.alreadyExists ? "" : "checked"} ${l.alreadyExists ? "disabled" : ""} />
              <span><b>${esc(l.srcLabel)}</b> ${l.srcPort ? `(${esc(l.srcPort)})` : ""} ↔ <b>${esc(l.dstLabel)}</b></span>
            </span>
            <span class="badge ${l.alreadyExists ? "ok" : ""}">${l.alreadyExists ? "Exists" : esc(l.protocol)}</span>
          </label>
        `).join("");
        out.innerHTML = `
          <div style="display:flex;flex-direction:column;gap:4px;margin-bottom:8px">${rows}</div>
          <button type="button" class="btn xs primary" id="v39-lldp-apply">✅ ${esc(t("v39LldpApplyBtn", "Apply Selected Links"))}</button>
        `;
        out.querySelector("#v39-lldp-apply")?.addEventListener("click", async () => {
          const chosen = [];
          out.querySelectorAll(".v39-lldp-chk:checked").forEach((c) => {
            const item = links[Number(c.dataset.idx)];
            if (item) chosen.push(item);
          });
          if (!chosen.length) return;
          const r2 = await fetchJson("/api/v39/lldp/apply", {
            method: "POST",
            headers: adminHeaders(),
            body: JSON.stringify({ links: chosen }),
          });
          out.textContent = `✅ Added ${r2.added} link(s) to topology.`;
        });
      } catch (e) {
        if (out) out.textContent = "❌ " + trMsg(e.message);
      }
    });
  }

  // ── 2. Status Page (/status) & Uptime Kuma Card (Telemetry Bubble) ────────
  function mountStatusPageCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v39-status-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v39-status-card";
      card.dataset.v26Cat = "telemetry";
      ensureCardVisibility(card);
      grid.appendChild(card);
    }
    const c = _spCfg || {};
    const active = Boolean(c.enabled !== false);
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>🟢 ${esc(t("v39StatusTitle", "Built-in Status Page (/status) & Uptime Kuma"))}</h2>
          <span class="badge ${active ? "ok" : ""}">${esc(active ? t("v37TotpOn", "Enabled") : t("notConfiguredLabel", "Not Configured"))}</span>
        </div>
        <div style="display:flex;gap:6px">
          <a href="/status" target="_blank" rel="noopener" class="btn xs" style="text-decoration:none">↗ ${esc(t("v39StatusOpenBtn", "Open /status"))}</a>
          <button type="button" class="btn xs primary" id="v39-sp-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      </div>
      <p class="hint">${esc(t("v39StatusHint", "Serve a clean standalone /status page for family, teammates, or clients showing critical services and incidents — plus optional Uptime Kuma status-page sync."))}</p>
      <div class="v24-row" style="gap:14px;margin:4px 0 8px">
        <label class="chk"><input type="checkbox" id="v39-sp-en" ${active ? "checked" : ""} /><span>${esc(t("v39StatusEnable", "Enable /status Page"))}</span></label>
        <label class="chk"><input type="checkbox" id="v39-sp-pub" ${c.publicAccess !== false ? "checked" : ""} /><span>${esc(t("v39StatusPublic", "Allow Public Access (even in Private Mode)"))}</span></label>
        <label class="chk"><input type="checkbox" id="v39-sp-kuma" ${c.kumaEnabled ? "checked" : ""} /><span>${esc(t("v39KumaEnable", "Sync Uptime Kuma"))}</span></label>
      </div>
      <div class="v24-row">
        <input id="v39-sp-title" type="text" placeholder="LAN NOC System Status" value="${esc(c.title || "")}" style="flex:1;min-width:170px" />
        <input id="v39-sp-kurl" type="text" placeholder="https://kuma.example.com" value="${esc(c.kumaUrl || "")}" style="flex:1;min-width:170px" />
        <input id="v39-sp-kslug" type="text" placeholder="default" value="${esc(c.kumaSlug || "")}" style="width:110px" />
      </div>
      <div class="hint" id="v39-sp-msg" style="margin-top:6px"></div>
    `;
    card.querySelector("#v39-sp-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v39-sp-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v39/status-page/config", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            enabled: Boolean(card.querySelector("#v39-sp-en")?.checked),
            publicAccess: Boolean(card.querySelector("#v39-sp-pub")?.checked),
            kumaEnabled: Boolean(card.querySelector("#v39-sp-kuma")?.checked),
            title: card.querySelector("#v39-sp-title")?.value?.trim() || "LAN NOC System Status",
            kumaUrl: card.querySelector("#v39-sp-kurl")?.value?.trim() || "",
            kumaSlug: card.querySelector("#v39-sp-kslug")?.value?.trim() || "",
          }),
        });
        _spCfg = res.config || _spCfg;
        mountStatusPageCard();
        const m2 = document.querySelector("#settings-v39-status-card #v39-sp-msg");
        if (m2) m2.textContent = t("v24SavedOk", "✓ Saved.");
        refreshKumaStats();
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });
  }

  function renderKumaStatsCard(d) {
    const grid = document.getElementById("stats-grid");
    if (!grid) return;
    let card = document.getElementById("v39-kuma-stats-card");
    if (!d || !d.enabled) {
      if (card) card.remove();
      return;
    }
    if (!card) {
      card = document.createElement("div");
      card.id = "v39-kuma-stats-card";
      card.className = "stats-chart-card";
      grid.appendChild(card);
    }
    const mons = d.monitors || [];
    const rows = mons.slice(0, 12).map((m) => `
      <div style="display:flex;justify-content:space-between;font-size:11.5px;padding:3px 0;border-bottom:1px solid var(--border)">
        <span>${m.up ? "🟢" : "🔴"} <b>${esc(m.name)}</b> <span class="hint">${esc(m.group || "")}</span></span>
        <span class="hint">${m.uptime24Pct != null ? `${m.uptime24Pct}%` : ""}${m.pingMs != null ? ` · ${m.pingMs}ms` : ""}</span>
      </div>
    `).join("");
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>🟢 Uptime Kuma</h3>
        <a href="/status" target="_blank" rel="noopener" class="btn xs" style="text-decoration:none">↗ /status</a>
      </div>
      ${d.error ? `<p class="hint">❌ ${esc(d.error)}</p>` : (rows || `<p class="hint">—</p>`)}
    `;
  }

  // ── 3. Oxidized-Lite Config Diff Viewer (Backups Bubble) ──────────────────
  function mountConfigDiffCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v39-diff-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v39-diff-card";
      card.dataset.v26Cat = "switches";
      ensureCardVisibility(card);
      grid.appendChild(card);
    }
    const d = _diffData || {};
    const devs = d.devices || [];
    const lines = (d.diff || []).map((ln) => {
      const col = ln.startsWith("+") && !ln.startsWith("+++")
        ? "background:rgba(34,197,94,0.14);color:#4ade80"
        : ln.startsWith("-") && !ln.startsWith("---")
        ? "background:rgba(239,68,68,0.14);color:#f87171"
        : ln.startsWith("@@") ? "color:#38bdf8" : "";
      return `<div style="padding:0 6px;${col}">${esc(ln)}</div>`;
    }).join("");
    card.innerHTML = `
      <div class="settings-card-head">
        <h2>📝 ${esc(t("v39DiffTitle", "Oxidized-Lite Config Diff Viewer"))}</h2>
        <button type="button" class="btn xs" id="v39-diff-ref">🔄 ${esc(t("v24RefreshBtn", "Refresh"))}</button>
      </div>
      <p class="hint">${esc(t("v39DiffHint", "Compare saved router & switch config snapshots line-by-line (+ green / - red) or store a new snapshot for drift tracking."))}</p>
      <div class="v24-row">
        <select id="v39-diff-dev" style="min-width:170px">
          ${devs.length ? devs.map((x) => `<option value="${esc(x.id)}" ${x.id === d.deviceId ? "selected" : ""}>${esc(x.id)} (${x.count})</option>`).join("") : `<option value="">—</option>`}
        </select>
        <input id="v39-snap-dev" type="text" placeholder="${esc(t("v39SnapDevPh", "Device name (e.g. core-sw1)"))}" style="flex:1;min-width:150px" />
        <button type="button" class="btn xs primary" id="v39-snap-add">＋ ${esc(t("v39SnapSaveBtn", "Save Snapshot"))}</button>
      </div>
      <textarea id="v39-snap-txt" rows="2" placeholder="${esc(t("v39SnapTxtPh", "Paste running-config / export text to save a new versioned snapshot…"))}" style="width:100%;margin-top:6px;font-family:ui-monospace,Consolas,monospace;font-size:11px"></textarea>
      <div class="hint" id="v39-diff-msg" style="margin-top:4px"></div>
      ${lines ? `<pre style="margin:8px 0 0;max-height:220px;overflow:auto;background:var(--surface);border:1px solid var(--border);border-radius:8px;padding:6px 0;font-size:11px;line-height:1.4">${lines}</pre>` : ""}
    `;
    card.querySelector("#v39-diff-dev")?.addEventListener("change", (ev) => loadConfigDiff(ev.target.value));
    card.querySelector("#v39-diff-ref")?.addEventListener("click", () => loadConfigDiff(card.querySelector("#v39-diff-dev")?.value || ""));
    card.querySelector("#v39-snap-add")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v39-diff-msg");
      const did = card.querySelector("#v39-snap-dev")?.value?.trim() || card.querySelector("#v39-diff-dev")?.value || "";
      const txt = card.querySelector("#v39-snap-txt")?.value || "";
      try {
        await fetchJson("/api/v39/config-snapshot", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({ deviceId: did, config: txt }),
        });
        await loadConfigDiff(did);
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });
  }

  // ── 4. BGP / OSPF & Multi-Cloud VPN Tunnels Card (Stats) ──────────────────
  function renderRoutingCard(d) {
    const grid = document.getElementById("stats-grid");
    if (!grid) return;
    let card = document.getElementById("v39-routing-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v39-routing-card";
      card.className = "stats-chart-card";
      grid.appendChild(card);
    }
    const list = d?.tunnels || [];
    const rows = list.map((x) => `
      <div style="display:flex;justify-content:space-between;align-items:center;font-size:11.5px;padding:3px 0;border-bottom:1px solid var(--border)">
        <span><span class="badge ok" style="font-size:10px">${esc(x.provider)}</span> <b>${esc(x.name)}</b></span>
        <span class="hint">${esc(x.detail || x.state)}</span>
      </div>
    `).join("");
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>🗺️ ${esc(t("v39RoutingTitle", "BGP / OSPF & Multi-Cloud Tunnels"))}</h3>
        <button type="button" class="btn xs" id="v39-rt-ref">🔄</button>
      </div>
      ${rows || `<div class="hint">${esc(t("v39RoutingNone", "No BGP/OSPF gateways or cloud VPN tunnels configured yet."))}</div>`}
    `;
    card.querySelector("#v39-rt-ref")?.addEventListener("click", refreshRouting);
  }

  // ── 5. Patch-Panel & QR Cable Label Matrix (Rack Tab) ─────────────────────
  function renderPortMatrixCard() {
    const rackView = document.getElementById("rack-view");
    if (!rackView) return;
    let card = document.getElementById("v39-port-matrix-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v39-port-matrix-card";
      card.className = "v24-card";
      rackView.appendChild(card);
    }
    const q = _matrixFilter.toLowerCase();
    const filtered = q
      ? _matrixRows.filter((r) => `${r.cableId} ${r.srcName} ${r.srcPort} ${r.dstName} ${r.dstPort} ${r.dstIp} ${r.vlan}`.toLowerCase().includes(q))
      : _matrixRows;
    const pageSize = 10;
    const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
    if (_matrixPage > totalPages) _matrixPage = totalPages;
    if (_matrixPage < 1) _matrixPage = 1;
    const slice = filtered.slice((_matrixPage - 1) * pageSize, _matrixPage * pageSize);
    const tbody = slice.map((r) => `
      <tr>
        <td><code>${esc(r.cableId)}</code></td>
        <td><b>${esc(r.srcName)}</b> <span class="hint">${esc(r.srcPort)}</span></td>
        <td>${r.online === false ? "🔴" : r.online ? "🟢" : "⚪"} <b>${esc(r.dstName)}</b> <span class="hint">${esc(r.dstPort)}</span></td>
        <td><code>${esc(r.dstIp || "—")}</code></td>
        <td>${esc(r.vlan || r.type)}</td>
      </tr>
    `).join("");
    card.innerHTML = `
      <div class="v24-head">
        <h3>🔌 ${esc(t("v39MatrixTitle", "Patch-Panel & QR Cable Label Matrix"))}</h3>
        <div class="v24-row" style="margin:0">
          <input id="v39-mx-q" type="text" placeholder="${esc(t("v38ChangesFilterPh", "Filter…"))}" value="${esc(_matrixFilter)}" style="width:140px" />
          <button type="button" class="btn xs primary" id="v39-mx-print">🖨 ${esc(t("v39MatrixPrintBtn", "Print QR Cable Labels"))}</button>
        </div>
      </div>
      ${tbody ? `<table class="v24-table"><thead><tr><th>ID</th><th>${esc(t("v39ColSrcPort", "Source / Port"))}</th><th>${esc(t("v39ColDevPort", "Device / Port"))}</th><th>IP</th><th>${esc(t("v39ColVlanType", "VLAN / Type"))}</th></tr></thead><tbody>${tbody}</tbody></table>` : `<div class="hint">—</div>`}
      ${filtered.length > pageSize ? `<div style="display:flex;align-items:center;gap:6px;margin-top:8px;font-size:11.5px">
        <button type="button" class="btn xs" id="v39-mx-prev" ${_matrixPage <= 1 ? "disabled" : ""}>◀</button>
        <span class="hint">${esc(t("v27SvcPage", "Page"))} ${_matrixPage} / ${totalPages} (${filtered.length})</span>
        <button type="button" class="btn xs" id="v39-mx-next" ${_matrixPage >= totalPages ? "disabled" : ""}>▶</button>
      </div>` : ""}
    `;
    card.querySelector("#v39-mx-q")?.addEventListener("input", (ev) => { _matrixFilter = ev.target.value; _matrixPage = 1; renderPortMatrixCard(); });
    card.querySelector("#v39-mx-prev")?.addEventListener("click", () => { _matrixPage = Math.max(1, _matrixPage - 1); renderPortMatrixCard(); });
    card.querySelector("#v39-mx-next")?.addEventListener("click", () => { _matrixPage = Math.min(totalPages, _matrixPage + 1); renderPortMatrixCard(); });
    card.querySelector("#v39-mx-print")?.addEventListener("click", async () => {
      const w = window.open("", "_blank");
      if (!w) return;
      const base = window.location.origin;
      // the labels promised QR codes but printed text only
      let qrById = {};
      try {
        const qj = await fetchJson(`/api/v39/port-matrix?qr=1&base=${encodeURIComponent(base)}`);
        (qj.rows || []).forEach((r) => { if (r.qr) qrById[r.cableId] = r.qr; });
      } catch (_) {}
      const labels = filtered.slice(0, 60).map((r) => `
        <div class="lbl">${qrById[r.cableId] ? `<div style="float:right;margin-left:6px">${qrById[r.cableId]}</div>` : ""}
          <div class="id">${esc(r.cableId)} · ${esc(r.vlan || r.type)}</div>
          <div class="line"><b>${esc(r.srcName)}</b> (${esc(r.srcPort)}) → <b>${esc(r.dstName)}</b></div>
          <div class="sub">${esc(r.dstIp || "")} · ${esc(base)}/?node=${esc(r.dstId)}</div>
        </div>
      `).join("");
      w.document.write(`<!doctype html><html><head><meta charset="utf-8"><title>LAN NOC Cable Labels</title>
        <style>body{font-family:system-ui,sans-serif;margin:16px}.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}.lbl{border:1px dashed #334155;border-radius:6px;padding:8px;font-size:11px}.id{font-weight:800;color:#0284c7;margin-bottom:3px}.sub{color:#64748b;font-size:9.5px;margin-top:3px;word-break:break-all}@media print{.np{display:none}}</style>
        </head><body><div class="np" style="margin-bottom:10px"><button onclick="window.print()">🖨 Print Labels</button></div><div class="grid">${labels}</div></body></html>`);
      w.document.close();
    });
  }

  async function loadConfigDiff(devId) {
    try {
      _diffData = await fetchJson(`/api/v39/config-diff?device=${encodeURIComponent(devId || "")}`);
      mountConfigDiffCard();
    } catch (_) {}
  }

  async function refreshKumaStats() {
    try {
      _kumaData = await fetchJson("/api/v39/uptime-kuma");
      renderKumaStatsCard(_kumaData);
    } catch (_) {}
  }

  async function refreshRouting() {
    try {
      _routingData = await fetchJson("/api/v39/routing-tunnels");
      renderRoutingCard(_routingData);
    } catch (_) {}
  }

  async function refreshPortMatrix() {
    try {
      const r = await fetchJson("/api/v39/port-matrix");
      _matrixRows = r.rows || [];
      renderPortMatrixCard();
    } catch (_) {}
  }

  // ── 6. Topbar Update Bubble, Modal & Self-Update Card (About Bubble) ──────
  function renderTopbarUpdatePill() {
    const verBadge = document.getElementById("app-version-badge");
    if (!verBadge || !verBadge.parentNode) return;
    let pill = document.getElementById("v39-update-pill");
    if (!_updInfo || !_updInfo.updateAvailable) {
      if (pill) pill.remove();
      return;
    }
    if (!pill) {
      pill = document.createElement("button");
      pill.id = "v39-update-pill";
      pill.type = "button";
      pill.className = "badge ok";
      pill.style.cssText = "cursor:pointer;margin-left:6px;font-weight:700;animation:pulse 2.4s infinite";
      verBadge.insertAdjacentElement("afterend", pill);
      pill.addEventListener("click", openUpdateModal);
    }
    pill.textContent = `🆕 v${_updInfo.latestVersion}`;
    pill.title = `${t("v39UpdAvailTip", "New version available — click to update")} (v${_updInfo.latestVersion})`;
  }

  function openUpdateModal() {
    let modal = document.getElementById("v39-update-modal");
    if (!modal) {
      modal = document.createElement("div");
      modal.id = "v39-update-modal";
      modal.className = "modal-backdrop";
      document.body.appendChild(modal);
      modal.addEventListener("click", (e) => { if (e.target === modal) modal.classList.remove("open"); });
    }
    const u = _updInfo || {};
    const modeLabel = {
      git: "Git (1-Click Pull & Restart)",
      windows_exe: "Windows Installer (1-Click Silent Upgrade)",
      docker: "Docker Container",
      kubernetes: "Kubernetes Pod",
      manual: "Manual",
    }[u.runtimeMode] || u.runtimeMode || "—";
    modal.innerHTML = `
      <div class="modal-card" style="max-width:520px;width:94%">
        <div class="modal-head">
          <h3>🚀 ${esc(t("v39UpdModalTitle", "Update LAN NOC"))}</h3>
          <button type="button" class="btn xs" id="v39-upd-close">✕</button>
        </div>
        <div style="padding:14px;display:flex;flex-direction:column;gap:10px">
          <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px">
            <span><b>v${esc(u.currentVersion || "?")}</b> → <span class="badge ok">v${esc(u.latestVersion || "?")}</span></span>
            <span class="badge">${esc(modeLabel)}</span>
          </div>
          ${u.releaseNotes ? `<pre style="margin:0;max-height:200px;overflow:auto;white-space:pre-wrap;font-size:11.5px;background:var(--surface);border:1px solid var(--border);border-radius:8px;padding:10px">${esc(u.releaseNotes)}</pre>` : ""}
          <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
            ${u.canOneClick
              ? `<button type="button" class="btn primary" id="v39-upd-run">⬆️ ${esc(t("v39UpdNowBtn", "Update Now"))}</button>`
              : `<button type="button" class="btn primary" id="v39-upd-copy">📋 ${esc(t("v39UpdCopyBtn", "Copy Update Command"))}</button>`
            }
            <a href="${esc(u.releaseUrl || "https://github.com/stsfin/lannoc/releases")}" target="_blank" rel="noopener" class="btn" style="text-decoration:none">↗ GitHub Release</a>
            ${u.windowsAssetUrl ? `<a href="${esc(u.windowsAssetUrl)}" target="_blank" rel="noopener" class="btn" style="text-decoration:none">🪟 Windows .exe</a>` : ""}
          </div>
          ${!u.canOneClick && u.cliHint ? `<code style="font-size:11.5px;padding:6px 8px;background:var(--surface);border:1px solid var(--border);border-radius:6px">${esc(u.cliHint)}</code>` : ""}
          <div class="hint" id="v39-upd-modal-msg"></div>
        </div>
      </div>
    `;
    modal.querySelector("#v39-upd-close")?.addEventListener("click", () => modal.classList.remove("open"));
    modal.querySelector("#v39-upd-copy")?.addEventListener("click", () => {
      if (navigator.clipboard && u.cliHint) navigator.clipboard.writeText(u.cliHint).catch(() => {});
      const m = modal.querySelector("#v39-upd-modal-msg");
      if (m) m.textContent = `✓ ${t("v39UpdCopied", "Command copied to clipboard.")}`;
    });
    modal.querySelector("#v39-upd-run")?.addEventListener("click", async () => {
      const m = modal.querySelector("#v39-upd-modal-msg");
      if (m) m.textContent = `⏳ ${t("v39UpdRunning", "Creating safety backup & updating…")}`;
      try {
        const res = await fetchJson("/api/v39/update/apply", { method: "POST", headers: adminHeaders(), body: JSON.stringify({}) });
        if (m) m.textContent = `✅ ${t("v39UpdSuccess", "Update started! Reloading in 5 seconds…")} (${res.mode || "ok"})`;
        setTimeout(() => window.location.reload(), 5000);
      } catch (e) {
        if (m) m.textContent = "❌ " + trMsg(e.message);
      }
    });
    modal.classList.add("open");
  }

  function mountUpdaterSettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v39-updater-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v39-updater-card";
      card.dataset.v26Cat = "about";
      ensureCardVisibility(card);
      grid.appendChild(card);
    }
    const u = _updInfo || {};
    const c = _updCfg || {};
    const avail = Boolean(u.updateAvailable);
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>🚀 ${esc(t("v39UpdCardTitle", "Software Updates & 1-Click Self-Update"))}</h2>
          <span class="badge ${avail ? "ok" : ""}">${avail ? `🆕 v${esc(u.latestVersion)}` : esc(t("v39UpdUpToDate", "Up to date"))}</span>
        </div>
        <div style="display:flex;gap:6px">
          <button type="button" class="btn xs" id="v39-upd-check">🔍 ${esc(t("v39UpdCheckBtn", "Check Now"))}</button>
          ${avail ? `<button type="button" class="btn xs primary" id="v39-upd-open">⬆️ ${esc(t("v39UpdNowBtn", "Update Now"))}</button>` : ""}
          <button type="button" class="btn xs primary" id="v39-upd-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      </div>
      <p class="hint">${esc(t("v39UpdCardHint", "Automatically checks GitHub Releases for new LAN NOC versions and shows a topbar badge. Supports 1-click Git pull & restart, silent Windows installer upgrades, or Watchtower / Portainer webhooks for Docker/Kubernetes."))}</p>
      <label class="chk" style="margin:4px 0 8px"><input type="checkbox" id="v39-upd-auto" ${c.autoCheck !== false ? "checked" : ""} /><span>${esc(t("v39UpdAutoChk", "Show Topbar Badge When New Version Is Available"))}</span></label>
      <div class="v24-row">
        <input id="v39-upd-hook" type="text" placeholder="${esc(t("v39UpdHookPh", "Optional Watchtower / Portainer Update Webhook URL (Docker/K8s)"))}" value="${esc(c.webhookUrl || "")}" style="flex:1.4;min-width:200px" />
        <input id="v39-upd-tok" type="password" placeholder="${esc(c.hasToken ? t("v36GitTokenSavedPh", "Webhook Token (saved)") : t("v39UpdTokPh", "Webhook Bearer Token (optional)"))}" style="flex:1;min-width:150px" />
      </div>
      <div class="hint" id="v39-upd-msg" style="margin-top:6px"></div>
    `;
    card.querySelector("#v39-upd-open")?.addEventListener("click", openUpdateModal);
    card.querySelector("#v39-upd-check")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v39-upd-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      await checkUpdates(true);
      const m2 = document.querySelector("#settings-v39-updater-card #v39-upd-msg");
      if (m2) m2.textContent = _updInfo?.updateAvailable
        ? `🆕 v${_updInfo.latestVersion} available!`
        : `✓ ${t("v39UpdUpToDate", "Up to date")} (v${_updInfo?.currentVersion || ""})`;
    });
    card.querySelector("#v39-upd-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v39-upd-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v39/update/config", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            autoCheck: Boolean(card.querySelector("#v39-upd-auto")?.checked),
            webhookUrl: card.querySelector("#v39-upd-hook")?.value?.trim() || "",
            webhookToken: card.querySelector("#v39-upd-tok")?.value?.trim() || "",
          }),
        });
        _updCfg = res.config || _updCfg;
        await checkUpdates(false);
        const m2 = document.querySelector("#settings-v39-updater-card #v39-upd-msg");
        if (m2) m2.textContent = t("v24SavedOk", "✓ Saved.");
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });
  }

  async function checkUpdates(force) {
    try {
      const [cfgRes, chkRes] = await Promise.all([
        fetchJson("/api/v39/update/config"),
        fetchJson(`/api/v39/update/check?force=${force ? "1" : "0"}`),
      ]);
      _updCfg = cfgRes.config || {};
      _updInfo = chkRes || {};
      if (_updCfg.autoCheck !== false) renderTopbarUpdatePill();
      else document.getElementById("v39-update-pill")?.remove();
      mountUpdaterSettingsCard();
    } catch (_) {}
  }

  async function loadConfigs() {
    try {
      const r = await fetchJson("/api/v39/status-page/config");
      _spCfg = r.config || {};
      mountLldpCard();
      mountStatusPageCard();
      mountUpdaterSettingsCard();
      loadConfigDiff("");
    } catch (_) {}
  }

  function refreshLanguage() {
    mountLldpCard();
    mountStatusPageCard();
    mountConfigDiffCard();
    mountUpdaterSettingsCard();
    renderTopbarUpdatePill();
    if (_kumaData) renderKumaStatsCard(_kumaData);
    if (_routingData) renderRoutingCard(_routingData);
    renderPortMatrixCard();
  }

  window.LanMapV39 = { refreshLanguage, refreshKumaStats, refreshRouting, refreshPortMatrix, checkUpdates, openUpdateModal };

  function boot() {
    loadConfigs();
    checkUpdates(false);
    refreshKumaStats();
    refreshRouting();
    document.getElementById("tab-settings")?.addEventListener("click", loadConfigs);
    document.getElementById("tab-stats")?.addEventListener("click", () => { refreshKumaStats(); refreshRouting(); });
    document.getElementById("tab-rack")?.addEventListener("click", refreshPortMatrix);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
