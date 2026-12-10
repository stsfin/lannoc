/* LAN NOC v2.9.0 UI Suite:
 * 1. Kubernetes Node-to-Pod Mini-View inside Device Inspector
 * 2. TrueNAS SCALE Storage Pool & ZFS Health Card (Stats)
 * 3. Speedtest Overlay Strip on WAN Latency Card
 * 4. Custom Map Annotations & Wall-Jack Sticky Notes (SVG overlay + Edit menu)
 * 5. Printable Homelab Runbook Binder (PDF) & Ansible Inventory (.ini/.json) in Export menu
 * 6. Port-Change & New-Service Diff Monitor Card (Stats)
 * 7. Shareable Read-Only Dashboard Profiles (?profile=<id> + Settings card)
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const trMsg = (s) => (window.LanMapI18n?.translateMsg?.(String(s || "")) || String(s || ""));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function adminHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      const tok = localStorage.getItem("lanmap_admin_token_v1");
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

  function fmtBytes(b) {
    const n = Number(b) || 0;
    if (n >= 1e12) return `${(n / 1e12).toFixed(2)} TB`;
    if (n >= 1e9) return `${(n / 1e9).toFixed(1)} GB`;
    if (n >= 1e6) return `${(n / 1e6).toFixed(0)} MB`;
    return `${n} B`;
  }

  // -------------------------------------------------------------------------
  // 1. Kubernetes Node-to-Pod Mini-View (Device Inspector)
  // -------------------------------------------------------------------------
  let cachedK8sPods = [];

  async function refreshK8sPodsCache() {
    try {
      const j = await fetchJson("/api/v24/containers");
      if (j.kubernetes?.ok && Array.isArray(j.kubernetes.pods)) {
        cachedK8sPods = j.kubernetes.pods;
      }
    } catch (_) {}
  }

  function renderInspectorK8sHtml(node) {
    if (!node || !cachedK8sPods.length) return "";
    const ips = new Set([...(node.ips || []), node.ip].filter(Boolean));
    const lbl = String(node.label || "").toLowerCase();
    const nid = String(node.id || "").toLowerCase();
    const matched = cachedK8sPods.filter((p) => {
      const nn = String(p.nodeName || "").toLowerCase();
      const hip = String(p.hostIP || "");
      return (hip && ips.has(hip)) || (nn && (lbl === nn || lbl.includes(nn) || nid.includes(nn)));
    });
    if (!matched.length) return "";
    const running = matched.filter((p) => p.running).length;
    const rows = matched.slice(0, 12).map((p) => `
      <div class="kv-row" style="font-size:11px">
        <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:170px" title="${esc(p.namespace)}/${esc(p.name)}">${esc(p.namespace)}/${esc(p.name)}</span>
        <span style="color:${p.running ? "var(--green)" : "#fbbf24"};white-space:nowrap">${esc(p.phase)} (${esc(p.ready)})${p.restarts ? ` · ↻${p.restarts}` : ""}</span>
      </div>
    `).join("");
    const more = matched.length > 12 ? `<div class="hint" style="font-size:10.5px;margin-top:3px">+ ${matched.length - 12} more</div>` : "";
    return `
      <div class="kv-box">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;margin-bottom:4px">
          <span style="font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:0.4px">☸️ ${esc(t("v29K8sNodePods", "Kubernetes Pods"))}</span>
          <span class="badge ok" style="font-size:10px">${running}/${matched.length}</span>
        </div>
        ${rows}${more}
      </div>
    `;
  }

  // -------------------------------------------------------------------------
  // 2. TrueNAS SCALE Storage Pool & ZFS Health Card (Stats)
  // -------------------------------------------------------------------------
  function mountZfsCard() {
    const statsGrid = document.getElementById("stats-grid") || document.getElementById("stats-view");
    if (!statsGrid || document.getElementById("v29-zfs-card")) return;
    const card = document.createElement("div");
    card.id = "v29-zfs-card";
    card.className = "v24-card hidden";
    card.innerHTML = `
      <div class="v24-head">
        <h3>💽 ${esc(t("v29ZfsTitle", "TrueNAS Storage Pools & ZFS Health"))}</h3>
        <button type="button" class="btn xs" id="v29-zfs-refresh">🔄 ${esc(t("v24RefreshBtn", "Refresh"))}</button>
      </div>
      <div id="v29-zfs-body" class="hint">${esc(t("v24Loading", "Loading…"))}</div>
    `;
    statsGrid.appendChild(card);
    card.querySelector("#v29-zfs-refresh")?.addEventListener("click", loadZfsPools);
  }

  async function loadZfsPools() {
    const card = document.getElementById("v29-zfs-card");
    const body = document.getElementById("v29-zfs-body");
    if (!card || !body) return;
    try {
      const j = await fetchJson("/api/v29/truenas-pools");
      if (!j.configured) {
        card.classList.add("hidden");
        return;
      }
      card.classList.remove("hidden");
      if (!j.ok) {
        body.innerHTML = `<div class="v24-pill warn">⚠ ${esc(trMsg(j.error || "Unavailable"))}</div>`;
        return;
      }
      const pools = j.pools || [];
      if (!pools.length) {
        body.innerHTML = `<div class="hint">${esc(t("v29ZfsEmpty", "No ZFS pools reported."))}</div>`;
        return;
      }
      const trZfs = (raw) => {
        const up = String(raw || "").trim().toUpperCase();
        if (up === "ONLINE") return t("v29ZfsOnline", "ONLINE");
        if (up === "DEGRADED") return t("v29ZfsDegraded", "DEGRADED");
        if (up === "FAULTED") return t("v29ZfsFaulted", "FAULTED");
        if (up === "OFFLINE") return t("v29ZfsOffline", "OFFLINE");
        if (up === "FINISHED") return t("v29ZfsFinished", "FINISHED");
        if (up === "SCANNING") return t("v29ZfsScanning", "SCANNING");
        return String(raw || "");
      };
      body.innerHTML = pools.map((p) => {
        const col = !p.healthy || p.status !== "ONLINE" ? "#ef4444" : p.usedPct >= 85 ? "#f59e0b" : "#34d399";
        const pillCls = p.healthy && p.status === "ONLINE" ? "ok" : "err";
        return `
          <div style="padding:8px 10px;border-radius:8px;border:1px solid rgba(148,163,184,0.18);background:rgba(15,23,42,0.45);margin-bottom:8px">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
              <strong>${esc(p.name)}</strong>
              <span class="v24-pill ${pillCls}">${esc(trZfs(p.status))}</span>
            </div>
            <div style="height:7px;border-radius:999px;background:rgba(148,163,184,0.2);overflow:hidden;margin:6px 0">
              <div style="height:100%;width:${Math.min(100, p.usedPct)}%;background:${col}"></div>
            </div>
            <div style="display:flex;justify-content:space-between;font-size:11px;color:var(--muted,#94a3b8)">
              <span>${fmtBytes(p.usedBytes)} / ${fmtBytes(p.sizeBytes)} (${p.usedPct}%)</span>
              <span>${esc(t("v29ZfsFree", "Free"))}: ${fmtBytes(p.freeBytes)}${p.scrubState ? ` · ${esc(t("v29ZfsScrub", "Scrub"))}: ${esc(trZfs(p.scrubState))}` : ""}</span>
            </div>
          </div>
        `;
      }).join("");
    } catch (_) {
      card.classList.add("hidden");
    }
  }

  // -------------------------------------------------------------------------
  // 3. Port-Change & New-Service Diff Card (Stats)
  // -------------------------------------------------------------------------
  function mountPortDiffCard() {
    const statsGrid = document.getElementById("audit-grid") || document.getElementById("stats-grid") || document.getElementById("stats-view");
    if (!statsGrid || document.getElementById("v29-portdiff-card")) return;
    const card = document.createElement("div");
    card.id = "v29-portdiff-card";
    card.className = "v24-card";
    card.innerHTML = `
      <div class="v24-head">
        <h3>🔎 ${esc(t("v29PortDiffTitle", "Port-Change & New-Service Diff"))}</h3>
        <div class="v24-row" style="margin:0">
          <button type="button" class="btn xs primary" id="v29-port-save">📌 ${esc(t("v29PortSaveBase", "Save Baseline"))}</button>
          <button type="button" class="btn xs" id="v29-port-refresh">🔄</button>
        </div>
      </div>
      <div id="v29-portdiff-body" class="hint">${esc(t("v24Loading", "Loading…"))}</div>
    `;
    statsGrid.appendChild(card);
    card.querySelector("#v29-port-refresh")?.addEventListener("click", loadPortDiff);
    card.querySelector("#v29-port-save")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v29/port-baseline", { method: "POST", headers: adminHeaders(), body: "{}" });
        loadPortDiff();
      } catch (err) {
        alert(trMsg(err.message || err));
      }
    });
  }

  async function loadPortDiff() {
    const body = document.getElementById("v29-portdiff-body");
    if (!body) return;
    try {
      const j = await fetchJson("/api/v29/port-baseline");
      if (!j.hasBaseline) {
        body.innerHTML = `<div class="hint">${esc(t("v29PortNoBase", "No port baseline saved yet. Click 📌 Save Baseline to track newly opened or closed ports across your LAN."))} (${j.trackedDevices || 0} devices)</div>`;
        return;
      }
      const changes = j.changes || [];
      if (!changes.length) {
        body.innerHTML = `<div class="v24-pill ok">✓ ${esc(t("v29PortClean", "No port changes detected since baseline"))} (${esc((j.savedAt || "").slice(0, 16).replace("T", " "))})</div>`;
        return;
      }
      body.innerHTML = changes.map((c) => {
        const add = (c.addedPorts || []).map((p) => `<span class="v24-pill warn">+${p}</span>`).join(" ");
        const rem = (c.removedPorts || []).map((p) => `<span class="v24-pill" style="opacity:0.7">-${p}</span>`).join(" ");
        return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:5px 0;border-bottom:1px solid rgba(148,163,184,0.14);font-size:12px"><span><b>${esc(c.label)}</b> <small class="hint">${esc(c.ip)}</small></span><div>${add} ${rem}</div></div>`;
      }).join("");
    } catch (err) {
      body.textContent = `⚠ ${trMsg(err.message || err)}`;
    }
  }

  // -------------------------------------------------------------------------
  // 4. Speedtest Correlation Strip on WAN Latency Card
  // -------------------------------------------------------------------------
  async function mountSpeedtestOverlay() {
    const latChart = document.getElementById("wan-lat-chart");
    if (!latChart || document.getElementById("v29-st-overlay")) return;
    try {
      const st = await fetchJson("/api/speedtest").catch(() => null);
      if (!st || (!st.downloadMbps && !st.last)) return;
      const d = st.last || st;
      if (!d.downloadMbps && !d.uploadMbps) return;
      const strip = document.createElement("div");
      strip.id = "v29-st-overlay";
      strip.style.cssText = "margin-top:8px;padding:7px 10px;border-radius:8px;background:rgba(15,23,42,0.5);border:1px solid rgba(56,189,248,0.28);display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;font-size:11.5px";
      strip.innerHTML = `
        <span>⚡ <b>${esc(t("v29SpeedOverlayLbl", "Latest ISP Speedtest"))}</b></span>
        <span style="color:#38bdf8">↓ <b>${Number(d.downloadMbps || 0).toFixed(1)}</b> Mbps</span>
        <span style="color:#34d399">↑ <b>${Number(d.uploadMbps || 0).toFixed(1)}</b> Mbps</span>
        ${d.pingMs != null ? `<span style="color:#fbbf24">📶 <b>${Number(d.pingMs).toFixed(1)}</b> ms</span>` : ""}
      `;
      latChart.parentElement?.appendChild(strip);
    } catch (_) {}
  }

  // -------------------------------------------------------------------------
  // 5. Custom Map Annotations & Wall-Jack Sticky Notes (SVG)
  // -------------------------------------------------------------------------
  let annotations = [];

  async function loadAnnotations() {
    try {
      const j = await fetchJson("/api/v29/annotations");
      if (j.ok && Array.isArray(j.annotations)) annotations = j.annotations;
      renderAnnotationsOnMap();
    } catch (_) {}
  }

  async function persistAnnotations() {
    try {
      const j = await fetchJson("/api/v29/annotations", {
        method: "POST",
        headers: adminHeaders(),
        body: JSON.stringify({ annotations }),
      });
      if (j.ok && Array.isArray(j.annotations)) annotations = j.annotations;
    } catch (_) {}
  }

  function renderAnnotationsOnMap() {
    const layer = document.getElementById("nodes-layer");
    if (!layer) return;
    layer.querySelectorAll(".v29-ann-group").forEach((el) => el.remove());
    const ns = "http://www.w3.org/2000/svg";
    for (const ann of annotations) {
      const g = document.createElementNS(ns, "g");
      g.classList.add("v29-ann-group");
      g.setAttribute("transform", `translate(${ann.x}, ${ann.y})`);
      g.style.cursor = "move";
      const icon = ann.kind === "jack" ? "🔌" : ann.kind === "warning" ? "⚠️" : "📌";
      const label = `${icon} ${ann.text}`;
      const w = Math.max(120, Math.min(280, label.length * 6.8 + 26));
      const h = 28;
      const rect = document.createElementNS(ns, "rect");
      rect.setAttribute("width", String(w));
      rect.setAttribute("height", String(h));
      rect.setAttribute("rx", "7");
      rect.setAttribute("fill", "rgba(15, 23, 42, 0.92)");
      rect.setAttribute("stroke", ann.color || "#f59e0b");
      rect.setAttribute("stroke-width", "1.5");
      rect.setAttribute("stroke-dasharray", ann.kind === "jack" ? "3 2" : "");
      const txt = document.createElementNS(ns, "text");
      txt.setAttribute("x", "9");
      txt.setAttribute("y", "18");
      txt.setAttribute("fill", "#f8fafc");
      txt.setAttribute("font-size", "11");
      txt.setAttribute("font-weight", "600");
      txt.textContent = label.length > 38 ? label.slice(0, 37) + "…" : label;
      g.appendChild(rect);
      g.appendChild(txt);

      // Drag to reposition, double-click to edit/delete
      g.addEventListener("dblclick", (e) => {
        e.stopPropagation();
        if (document.body.classList.contains("readonly-mode")) return;
        const next = prompt(t("v29AnnEditPrompt", "Edit note text (leave empty to delete):"), ann.text);
        if (next === null) return;
        if (!next.trim()) annotations = annotations.filter((a) => a.id !== ann.id);
        else ann.text = next.trim();
        renderAnnotationsOnMap();
        persistAnnotations();
      });
      g.addEventListener("mousedown", (e) => {
        if (e.button !== 0 || document.body.classList.contains("readonly-mode")) return;
        e.stopPropagation();
        const sx = e.clientX, sy = e.clientY, ox = ann.x, oy = ann.y;
        const sc = window.LanMapApp?.getView?.()?.scale || 1;
        let moved = false;
        const onMove = (ev) => {
          const dx = (ev.clientX - sx) / sc;
          const dy = (ev.clientY - sy) / sc;
          if (Math.abs(dx) > 2 || Math.abs(dy) > 2) moved = true;
          ann.x = Math.round((ox + dx) / 10) * 10;
          ann.y = Math.round((oy + dy) / 10) * 10;
          g.setAttribute("transform", `translate(${ann.x}, ${ann.y})`);
        };
        const onUp = () => {
          window.removeEventListener("mousemove", onMove);
          window.removeEventListener("mouseup", onUp);
          if (moved) persistAnnotations();
        };
        window.addEventListener("mousemove", onMove);
        window.addEventListener("mouseup", onUp);
      });
      layer.appendChild(g);
    }
  }

  function mountEditAndExportButtons() {
    // 1. Add Map Note in Edit dropdown
    const addSwBtn = document.getElementById("btn-add-switch");
    if (addSwBtn && !document.getElementById("btn-v29-add-note")) {
      const b = document.createElement("button");
      b.type = "button";
      b.id = "btn-v29-add-note";
      b.className = "btn admin-only";
      b.textContent = `📌 ${t("v29AddNoteBtn", "Add Map Note / Wall Jack")}`;
      b.addEventListener("click", () => {
        const text = prompt(t("v29AnnNewPrompt", "Note or Wall-Jack label (e.g. Patch #14 → Living Room):"));
        if (!text || !text.trim()) return;
        const kind = text.toLowerCase().includes("patch") || text.includes("→") ? "jack" : "note";
        annotations.push({ id: `ann-${Date.now()}`, x: 180, y: 120, text: text.trim(), kind, color: kind === "jack" ? "#38bdf8" : "#f59e0b" });
        renderAnnotationsOnMap();
        persistAnnotations();
      });
      addSwBtn.parentElement?.appendChild(b);
    }

    // 2. Printable Homelab Binder (PDF) + Ansible Inventory in Export dropdown
    const expBtn = document.getElementById("btn-export-md") || document.getElementById("btn-export-csv") || document.getElementById("btn-export-json");
    if (expBtn && !document.getElementById("btn-v29-binder")) {
      const binder = document.createElement("button");
      binder.type = "button";
      binder.id = "btn-v29-binder";
      binder.className = "btn";
      binder.textContent = `📖 ${t("v29BinderBtn", "Printable Homelab Binder (PDF)")}`;
      binder.addEventListener("click", openPrintableBinder);
      expBtn.parentElement?.appendChild(binder);

      const ans = document.createElement("button");
      ans.type = "button";
      ans.id = "btn-v29-ansible";
      ans.className = "btn";
      ans.textContent = `🤖 ${t("v29AnsibleExportBtn", "Ansible Inventory (.ini)")}`;
      ans.addEventListener("click", () => {
        window.open("/api/v29/ansible/inventory?format=ini", "_blank");
      });
      expBtn.parentElement?.appendChild(ans);
    }
  }

  async function openPrintableBinder() {
    const data = window.LanMapApp?.getData?.() || { nodes: [], links: [] };
    const nodes = data.nodes || [];
    const links = data.links || [];
    let racks = [];
    try {
      const rj = await fetchJson("/api/v24/racks");
      if (rj.ok && Array.isArray(rj.cabinets)) racks = rj.cabinets;
    } catch (_) {}
    const w = window.open("", "_blank");
    if (!w) return alert("Please allow popups to open the Printable Homelab Binder.");
    const devRows = nodes.map((n) => `<tr><td><b>${esc(n.label || n.id)}</b></td><td>${esc((n.ips || [n.ip || ""]).join(", "))}</td><td>${esc(n.mac || "—")}</td><td>${esc(n.room || "—")}</td><td>${esc(n.category || "—")}</td><td>${n.online === false ? "Offline" : "Online"}</td></tr>`).join("");
    const rackHtml = racks.map((c) => {
      const tw = (c.slots || []).reduce((a, s) => a + (Number(s.watts) || 0), 0);
      const sRows = (c.slots || []).slice().sort((a, b) => b.startU - a.startU).map((s) => `<tr><td>U${s.startU} (${s.heightU}U)</td><td>${esc(s.label)}</td><td>${esc(s.side)}</td><td>${s.watts}W</td></tr>`).join("");
      return `<h3>${esc(c.name)} (${c.width}, ${c.totalU}U · ${tw.toFixed(1)}W)</h3><table><thead><tr><th>Slot</th><th>Device</th><th>Side</th><th>Power</th></tr></thead><tbody>${sRows || "<tr><td colspan='4'>Empty</td></tr>"}</tbody></table>`;
    }).join("");
    const runbooks = nodes.filter((n) => n.runbook || n.notes).map((n) => `<div><b>${esc(n.label || n.id)}</b> (${esc((n.ips || [])[0] || "")}):<pre>${esc(n.runbook || n.notes)}</pre></div>`).join("");
    w.document.write(`<!doctype html><html><head><meta charset="utf-8"><title>LAN NOC Homelab Binder</title><style>body{font-family:system-ui,sans-serif;color:#111;margin:24px;line-height:1.45}h1,h2,h3{margin-top:20px}table{width:100%;border-collapse:collapse;font-size:12px;margin:8px 0}th,td{border:1px solid #cbd5e1;padding:5px 8px;text-align:left}th{background:#f1f5f9}pre{background:#f8fafc;border:1px solid #e2e8f0;padding:8px;white-space:pre-wrap;font-size:11.5px}.noprint{margin-bottom:14px}@media print{.noprint{display:none}}</style></head><body><div class="noprint"><button onclick="window.print()" style="padding:8px 16px;font-size:14px;cursor:pointer">🖨 Print / Save as PDF</button></div><h1>🗺️ LAN NOC — Homelab Runbook Binder</h1><p>Generated ${new Date().toLocaleString()} · ${nodes.length} devices · ${links.length} links</p><h2>1. Device & IPAM Inventory</h2><table><thead><tr><th>Device</th><th>IP(s)</th><th>MAC</th><th>Room</th><th>Category</th><th>Status</th></tr></thead><tbody>${devRows}</tbody></table><h2>2. Rack Elevations & Power</h2>${rackHtml || "<p>No racks configured.</p>"}<h2>3. Device Runbooks & Notes</h2>${runbooks || "<p>No device runbooks recorded.</p>"}</body></html>`);
    w.document.close();
  }

  // -------------------------------------------------------------------------
  // 6. Shareable Read-Only Dashboard Profiles (?profile=<id>)
  // -------------------------------------------------------------------------
  let cachedProfiles = [];

  async function applyUrlProfileIfPresent() {
    const pid = new URLSearchParams(window.location.search).get("profile");
    if (!pid) return;
    try {
      const j = await fetchJson("/api/v29/profiles");
      const prof = (j.profiles || []).find((p) => p.id === pid);
      if (!prof) return;
      const allowed = new Set(prof.tabs || ["map"]);
      const tabIds = ["map", "table", "rack", "ipam", "zigbee", "services", "stats", "settings"];
      for (const tid of tabIds) {
        const el = document.getElementById(`tab-${tid}`);
        if (el) el.style.display = allowed.has(tid) ? "" : "none";
      }
      if (prof.readOnly) document.body.classList.add("readonly-mode");
      if (prof.defaultTab) document.getElementById(`tab-${prof.defaultTab}`)?.click();
    } catch (_) {}
  }

  function mountProfilesSettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid || document.getElementById("settings-v29-profiles-card")) return;
    const card = document.createElement("div");
    card.className = "settings-card";
    card.id = "settings-v29-profiles-card";
    card.dataset.v26Cat = "security";
    card.innerHTML = `
      <div class="settings-card-head">
        <h2>👥 ${esc(t("v29ProfilesTitle", "Shareable Dashboard Profiles"))}</h2>
        <button type="button" class="btn xs primary" id="v29-prof-add">＋ ${esc(t("v29ProfNewBtn", "New Profile"))}</button>
      </div>
      <p class="hint">${esc(t("v29ProfilesHint", "Create read-only shareable URLs (?profile=id) with only selected tabs visible (e.g. Family / Guest Status or NOC Wallboard)."))}</p>
      <div id="v29-prof-list" class="hint">${esc(t("v24Loading", "Loading…"))}</div>
    `;
    grid.appendChild(card);
    card.querySelector("#v29-prof-add")?.addEventListener("click", async () => {
      const name = prompt(t("v29ProfNamePrompt", "Profile name (e.g. Guest Status):"));
      if (!name || !name.trim()) return;
      const tabsStr = prompt("Visible tabs (comma-separated: map,table,rack,ipam,zigbee,services,stats):", "map,zigbee,stats");
      const tabs = (tabsStr || "map").split(",").map((s) => s.trim().toLowerCase()).filter(Boolean);
      const id = name.trim().toLowerCase().replace(/[^a-z0-9]+/g, "-").slice(0, 24) || `prof-${Date.now()}`;
      cachedProfiles.push({ id, name: name.trim(), tabs, readOnly: true, defaultTab: tabs[0] || "map" });
      await saveProfilesUi();
    });
    loadProfilesUi();
  }

  async function saveProfilesUi() {
    try {
      const j = await fetchJson("/api/v29/profiles", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ profiles: cachedProfiles }) });
      if (j.ok && Array.isArray(j.profiles)) cachedProfiles = j.profiles;
      renderProfilesUi();
    } catch (err) {
      alert(trMsg(err.message || err));
    }
  }

  async function loadProfilesUi() {
    try {
      const j = await fetchJson("/api/v29/profiles");
      cachedProfiles = Array.isArray(j.profiles) ? j.profiles : [];
      renderProfilesUi();
    } catch (_) {}
  }

  function renderProfilesUi() {
    const el = document.getElementById("v29-prof-list");
    if (!el) return;
    const locTab = (tb) => {
      const btn = document.getElementById("tab-" + tb);
      const txt = btn ? btn.textContent.trim() : "";
      return txt || tb;
    };
    el.innerHTML = cachedProfiles.map((p) => {
      const url = `${location.origin}${location.pathname}?profile=${encodeURIComponent(p.id)}`;
      const dispName = p.name === "Family / Guest Status"
        ? t("v29ProfDefaultFamily", "Family / Guest Status")
        : (p.name === "NOC Operations (Read-Only)"
          ? t("v29ProfDefaultNoc", "NOC Operations (Read-Only)")
          : p.name);
      const dispTabs = (p.tabs || []).map(locTab).join(", ");
      return `
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;padding:6px 0;border-bottom:1px solid rgba(148,163,184,0.14);font-size:12px">
          <div><b>${esc(dispName)}</b> <span class="hint">(${esc(dispTabs)})</span></div>
          <div style="display:flex;gap:5px">
            <a class="btn xs" href="${esc(url)}" target="_blank">↗ ${esc(t("v24OpenLinkBtn", "Open"))}</a>
            <button type="button" class="btn xs" data-prof-copy="${esc(url)}">📋 ${esc(t("v28CopyBtn", "Copy"))}</button>
            <button type="button" class="btn xs" data-prof-ren="${esc(p.id)}" data-prof-name="${esc(dispName)}" title="${esc(t("v50WsRename", "Rename"))}">✏️</button>
            <button type="button" class="btn xs danger" data-prof-del="${esc(p.id)}">🗑</button>
          </div>
        </div>
      `;
    }).join("") || `<div class="hint">—</div>`;

    el.querySelectorAll("[data-prof-copy]").forEach((btn) => {
      btn.addEventListener("click", () => {
        navigator.clipboard?.writeText(btn.dataset.profCopy || "").then(() => {
          btn.textContent = "✓";
          setTimeout(() => { btn.textContent = `📋 ${t("v28CopyBtn", "Copy")}`; }, 1200);
        }).catch(() => {});
      });
    });
    el.querySelectorAll("[data-prof-ren]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const next = prompt(t("v29ProfNamePrompt", "Profile name:"), btn.dataset.profName || "");
        if (!next || !next.trim()) return;
        const target = cachedProfiles.find((x) => x.id === btn.dataset.profRen);
        if (target) {
          target.name = next.trim().slice(0, 60);
          await saveProfilesUi();
        }
      });
    });
    el.querySelectorAll("[data-prof-del]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        cachedProfiles = cachedProfiles.filter((x) => x.id !== btn.dataset.profDel);
        await saveProfilesUi();
      });
    });
  }

  function refreshLanguage() {
    document.getElementById("v29-zfs-card")?.remove();
    document.getElementById("v29-portdiff-card")?.remove();
    document.getElementById("settings-v29-profiles-card")?.remove();
    mountZfsCard();
    loadZfsPools();
    mountPortDiffCard();
    loadPortDiff();
    mountProfilesSettingsCard();
  }

  window.LanMapV29 = {
    refreshLanguage,
    renderInspectorK8sHtml,
    renderAnnotationsOnMap,
    openPrintableBinder,
  };

  function boot() {
    applyUrlProfileIfPresent();
    mountZfsCard();
    mountPortDiffCard();
    mountProfilesSettingsCard();
    mountEditAndExportButtons();
    refreshK8sPodsCache();
    loadZfsPools();
    loadPortDiff();
    loadAnnotations();
    setTimeout(mountSpeedtestOverlay, 800);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 260));
  } else {
    setTimeout(boot, 260);
  }
})();
