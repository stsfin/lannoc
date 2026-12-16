/* LAN NOC v4.2 — Phase 2 Visibility, Security & Operations UI:
 * 1. SSL/TLS Certificate Watchtower (Stats)
 * 2. Rogue DHCP & ARP Spoof Guard (Stats)
 * 3. WAN Speedtest Tracker w/ SVG Sparkline (Stats)
 * 4. Docker Compose & Port-Map Visualizer (Stats)
 * 5. Incident Timeline & Device Runbooks (Stats)
 * 6. Topology Time-Travel Slider, Visual Path Tracer, Wi-Fi Heatmap,
 *    Discovered Devices Inbox & NOC Wallboard Mode (Map Tools + Ctrl+K)
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const trMsg = (s) => (window.LanMapI18n?.translateMsg?.(String(s || "")) || String(s || ""));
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

  function openModal(id, title, bodyHtml) {
    let m = document.getElementById(id);
    if (!m) {
      m = document.createElement("div");
      m.id = id;
      m.className = "modal-backdrop";
      document.body.appendChild(m);
      m.addEventListener("click", (e) => { if (e.target === m) m.classList.remove("open"); });
    }
    m.innerHTML = `
      <div class="modal-card" style="max-width:660px;width:94%;max-height:86vh;display:flex;flex-direction:column">
        <div class="modal-head">
          <h3>${title}</h3>
          <button type="button" class="btn xs" id="${id}-close">✕</button>
        </div>
        <div style="padding:14px;overflow:auto;display:flex;flex-direction:column;gap:10px">${bodyHtml}</div>
      </div>
    `;
    m.querySelector(`#${id}-close`)?.addEventListener("click", () => m.classList.remove("open"));
    m.classList.add("open");
    return m;
  }

  function ensureCard(grid, id, titleHtml) {
    let card = document.getElementById(id);
    if (!card) {
      card = document.createElement("div");
      card.id = id;
      card.className = "stats-chart-card";
      card.innerHTML = `<div class="settings-card-head" style="margin-bottom:6px"><h3>${titleHtml}</h3></div><div class="hint">${esc(t("v24Loading", "Loading…"))}</div>`;
      grid.appendChild(card);
    }
    return card;
  }

  function renderCardError(card, titleHtml, err, retryFn) {
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>${titleHtml}</h3>
        <button type="button" class="btn xs v42-retry">↻</button>
      </div>
      <div class="hint" style="color:#f59e0b">⚠️ ${esc(trMsg(err?.message || err || "Error"))}</div>
    `;
    card.querySelector(".v42-retry")?.addEventListener("click", retryFn);
  }

  // ── 1. SSL/TLS Watchtower retired (unified into Audit -> Domains & SSL card) ─
  async function renderSslCard() {
    document.getElementById("v42-ssl-card")?.remove();
  }

  // ── 2. Rogue DHCP & ARP Spoof Guard Card (Audit) ──────────────────────────
  async function renderArpGuardCard() {
    const grid = document.getElementById("audit-grid") || document.getElementById("stats-grid");
    if (!grid) return;
    const titleHtml = `🛡️ ${esc(t("v42ArpTitle", "Rogue DHCP & ARP Spoof Guard"))}`;
    const card = ensureCard(grid, "v42-arp-card", titleHtml);
    try {
      const d = await fetchJson("/api/v42/arp-guard");
      const alerts = d.alerts || [];
      const col = alerts.length ? "#ef4444" : "#22c55e";
      card.innerHTML = `
        <div class="settings-card-head" style="margin-bottom:6px">
          <div style="display:flex;align-items:center;gap:8px">
            <h3>🛡️ ${esc(t("v42ArpTitle", "Rogue DHCP & ARP Spoof Guard"))}</h3>
            <span class="badge" style="color:${col};border-color:${col}">${alerts.length ? `${alerts.length} ${esc(t("v42AlertsWord", "Alerts"))}` : esc(t("v42CleanWord", "Clean"))}</span>
          </div>
          <button type="button" class="btn xs" id="v42-arp-ok">✓ ${esc(t("v42ArpApprove", "Approve Baseline"))}</button>
        </div>
        <div class="hint" style="font-size:11px;margin-bottom:6px">${esc(t("v42ArpBaseLbl", "Baseline"))}: ${d.baselineCount} · ${esc(t("v42ArpLiveLbl", "Live ARP"))}: ${d.liveArpCount}</div>
        ${alerts.length ? alerts.slice(0, 6).map((a) => `<div style="font-size:11.5px;padding:3px 0;border-bottom:1px solid var(--border);color:#f59e0b">⚠️ ${esc(a.detail)}</div>`).join("") : `<div class="hint">✅ ${esc(t("v42ArpClean", "No MAC flips or suspicious ARP spoofing detected."))}</div>`}
      `;
      card.querySelector("#v42-arp-ok")?.addEventListener("click", async () => {
        await fetchJson("/api/v42/arp-guard/approve", { method: "POST", headers: adminHeaders(), body: "{}" });
        renderArpGuardCard();
      });
      mountDependencyChips(true);
    } catch (e) { renderCardError(card, titleHtml, e, renderArpGuardCard); }
  }

  // ── 3. WAN Speedtest Tracker Card (Stats) ─────────────────────────────────
  async function renderSpeedCard() {
    const grid = document.getElementById("stats-grid");
    if (!grid) return;
    const titleHtml = `📈 ${esc(t("v42SpeedTitle", "WAN Speedtest Tracker"))}`;
    const card = ensureCard(grid, "v42-speed-card", titleHtml);
    try {
      const d = await fetchJson("/api/v42/speedtest");
      const hist = d.history || [];
      const last = hist[hist.length - 1];
      const maxM = Math.max(10, ...hist.map((x) => Number(x.downMbps || 0)));
      const pts = hist.map((x, i) => {
        const px = hist.length > 1 ? Math.round((i / (hist.length - 1)) * 280) : 140;
        const py = Math.round(52 - (Number(x.downMbps || 0) / maxM) * 44);
        return `${px},${py}`;
      }).join(" ");
      card.innerHTML = `
        <div class="settings-card-head" style="margin-bottom:6px">
          <h3>📈 ${esc(t("v42SpeedTitle", "WAN Speedtest Tracker"))}</h3>
          <button type="button" class="btn xs primary" id="v42-sp-run">▶ ${esc(t("v42SpeedRun", "Run Test"))}</button>
        </div>
        <div style="display:flex;gap:12px;align-items:center;margin-bottom:6px;font-size:12px">
          <span>⬇ <b>${last ? `${last.downMbps} Mbps` : "—"}</b></span>
          <span>⏱ <b>${last ? `${last.pingMs} ms` : "—"}</b></span>
          <span class="hint">${last ? esc(last.ts) : ""}</span>
        </div>
        ${hist.length ? `<svg viewBox="0 0 280 56" style="width:100%;height:56px"><polyline fill="none" stroke="#38bdf8" stroke-width="2" points="${pts}"/></svg>` : `<div class="hint">${esc(t("v42SpeedEmpty", "Run a WAN benchmark to start plotting historical throughput."))}</div>`}
        <div id="v42-sp-msg" class="hint" style="margin-top:4px;font-size:11px">${last?.error ? `⚠️ ${esc(last.error)}` : ""}</div>
      `;
      card.querySelector("#v42-sp-run")?.addEventListener("click", async (e) => {
        e.preventDefault();
        e.stopPropagation();
        const sv = document.getElementById("stats-view");
        const savedScroll = sv ? sv.scrollTop : 0;
        const btn = e.currentTarget;
        const msg = card.querySelector("#v42-sp-msg");
        btn.disabled = true;
        btn.textContent = "⏳…";
        if (msg) msg.textContent = t("v24Loading", "Loading…");
        try {
          await fetchJson("/api/v42/speedtest/run", { method: "POST", headers: adminHeaders(), body: "{}" });
          await renderSpeedCard();
          if (sv) sv.scrollTop = savedScroll;
        } catch (err) {
          btn.disabled = false;
          btn.textContent = `▶ ${t("v42SpeedRun", "Run Test")}`;
          if (msg) msg.textContent = "❌ " + trMsg(err?.message || err);
          if (sv) sv.scrollTop = savedScroll;
        }
      });
    } catch (e) { renderCardError(card, titleHtml, e, renderSpeedCard); }
  }

  // ── 4. Docker Compose & Port-Map Visualizer Card (Stats) ──────────────────
  async function renderDockerMapCard() {
    const grid = document.getElementById("stats-grid");
    if (!grid) return;
    const titleHtml = `🐳 ${esc(t("v42DockerTitle", "Docker Compose & Port-Map"))}`;
    const card = ensureCard(grid, "v42-docker-card", titleHtml);
    try {
      const d = await fetchJson("/api/v42/docker-map");
      const cols = d.collisions || [];
      const cs = d.containers || [];
      card.innerHTML = `
        <div class="settings-card-head" style="margin-bottom:6px">
          <h3>🐳 ${esc(t("v42DockerTitle", "Docker Compose & Port-Map"))}</h3>
          <span class="badge ${cols.length ? "warn" : "ok"}">${cs.length} containers${cols.length ? ` · ${cols.length} collisions` : ""}</span>
        </div>
        ${cols.map((c) => `<div style="font-size:11.5px;color:#f59e0b;margin-bottom:4px">⚠️ Port ${esc(c.port)} shared by ${esc(c.containers.join(", "))}</div>`).join("")}
        ${cs.slice(0, 8).map((c) => `<div style="display:flex;justify-content:space-between;font-size:11.5px;padding:3px 0;border-bottom:1px solid var(--border)">
          <span><b>${esc(c.name)}</b> <span class="hint">(${esc(c.network)})</span></span>
          <code>${esc((c.ports || []).slice(0, 4).join(", ") || c.ip || "internal")}</code>
        </div>`).join("") || `<div class="hint">${esc(t("v42DockerEmpty", "No Docker containers synced into topology yet."))}</div>`}
      `;
    } catch (e) { renderCardError(card, titleHtml, e, renderDockerMapCard); }
  }

  // ── 5. Incident Timeline & Device Runbooks Card (Audit) ───────────────────
  async function renderRunbooksCard() {
    const grid = document.getElementById("audit-grid") || document.getElementById("stats-grid");
    if (!grid) return;
    const titleHtml = `🧾 ${esc(t("v42RunbooksTitle", "Incident Timeline & Runbooks"))}`;
    const card = ensureCard(grid, "v42-runbooks-card", titleHtml);
    try {
      const d = await fetchJson("/api/v42/runbooks");
      const incs = d.incidents || [];
      const rbs = d.runbooks || {};
      const nodes = window.TOPOLOGY_DATA?.nodes || window.__lanmapTopology?.nodes || [];
      card.innerHTML = `
        <div class="settings-card-head" style="margin-bottom:6px">
          <h3>🧾 ${esc(t("v42RunbooksTitle", "Incident Timeline & Runbooks"))}</h3>
          <button type="button" class="btn xs" id="v42-rb-open">📖 ${esc(t("v42RunbooksEdit", "Runbooks"))}</button>
        </div>
        <div class="v24-row" style="margin-bottom:6px">
          <input id="v42-inc-t" type="text" placeholder="${esc(t("v42IncPh", "Log incident (e.g. WAN flap on ONT)"))}" style="flex:1;font-size:11.5px" />
          <button type="button" class="btn xs primary" id="v42-inc-add">＋</button>
        </div>
        ${incs.slice(0, 6).map((i) => `<div style="display:flex;justify-content:space-between;align-items:center;font-size:11.5px;padding:3px 0;border-bottom:1px solid var(--border)">
          <span style="${i.resolved ? "text-decoration:line-through;opacity:.65" : ""}"><b>${esc(i.title)}</b> <span class="hint">${esc(i.ts)}</span></span>
          <button type="button" class="btn xs v42-inc-res" data-id="${esc(i.id)}">${i.resolved ? "↺" : "✓"}</button>
        </div>`).join("") || `<div class="hint">${esc(t("v42IncEmpty", "No incidents logged yet."))}</div>`}
      `;
      card.querySelector("#v42-inc-add")?.addEventListener("click", async () => {
        const title = card.querySelector("#v42-inc-t")?.value?.trim();
        if (!title) return;
        await fetchJson("/api/v42/incidents/add", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ title }) });
        renderRunbooksCard();
      });
      card.querySelectorAll(".v42-inc-res").forEach((b) => b.addEventListener("click", async () => {
        await fetchJson("/api/v42/incidents/resolve", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) });
        renderRunbooksCard();
      }));
      card.querySelector("#v42-rb-open")?.addEventListener("click", () => {
        const opts = nodes.map((n) => `<option value="${esc(n.id)}">${esc(n.label || n.id)}</option>`).join("");
        const m = openModal("v42-rb-modal", `📖 ${esc(t("v42RunbooksTitle", "Device Recovery Runbooks"))}`, `
          <div class="v24-row">
            <select id="v42-rb-sel" style="flex:1">${opts}</select>
            <button type="button" class="btn xs primary" id="v42-rb-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
          </div>
          <textarea id="v42-rb-md" rows="10" placeholder="# Recovery Steps&#10;1. Check power & fiber LED&#10;2. Run Fiber ONT Auto-Recovery Flow" style="width:100%;font-family:ui-monospace,monospace;font-size:12px;padding:8px"></textarea>
          <div id="v42-rb-msg" class="hint"></div>
        `);
        const sel = m.querySelector("#v42-rb-sel");
        const ta = m.querySelector("#v42-rb-md");
        const loadCur = () => { if (sel && ta) ta.value = rbs[sel.value] || ""; };
        sel?.addEventListener("change", loadCur);
        loadCur();
        m.querySelector("#v42-rb-save")?.addEventListener("click", async () => {
          const nid = sel?.value;
          if (!nid) return;
          const res = await fetchJson("/api/v42/runbooks/save", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ nodeId: nid, markdown: ta.value }) });
          rbs[nid] = ta.value;
          m.querySelector("#v42-rb-msg").textContent = res.ok ? "✓ Saved runbook." : "Error";
        });
      });
    } catch (e) { renderCardError(card, titleHtml, e, renderRunbooksCard); }
  }

  // ── 6. Map Tools: Time-Travel, Path Tracer, Wi-Fi Heatmap, Inbox, Wallboard ─
  async function openTimeTravelModal() {
    const d = await fetchJson("/api/v42/timetravel");
    const snaps = d.snapshots || [];
    const m = openModal("v42-tt-modal", `🕰️ ${esc(t("v42TimeTravel", "Topology Time-Travel & Visual Diff"))}`, snaps.length ? `
      <input id="v42-tt-rng" type="range" min="0" max="${snaps.length - 1}" value="0" style="width:100%" />
      <div id="v42-tt-lbl" style="font-size:12px;font-weight:700"></div>
      <div id="v42-tt-out" class="hint">Slide to compare any Git snapshot against live topology.</div>
    ` : `<div class="hint">${esc(t("v42TimeTravelEmpty", "Initialize Git Topology Backup in Settings → Alerts & Backups to enable Time-Travel snapshots."))}</div>`);
    const rng = m.querySelector("#v42-tt-rng");
    const lbl = m.querySelector("#v42-tt-lbl");
    const out = m.querySelector("#v42-tt-out");
    const loadSnap = async () => {
      if (!rng) return;
      const s = snaps[Number(rng.value)];
      if (!s) return;
      lbl.textContent = `${s.sha} · ${s.date} — ${s.msg}`;
      out.textContent = "Comparing…";
      try {
        const diff = await fetchJson(`/api/v42/timetravel?sha=${encodeURIComponent(s.fullSha)}`);
        out.innerHTML = `
          <div style="color:#22c55e"><b>＋ Added (${(diff.added || []).length}):</b> ${(diff.added || []).map((x) => esc(x.label)).join(", ") || "—"}</div>
          <div style="color:#ef4444;margin-top:4px"><b>－ Removed (${(diff.removed || []).length}):</b> ${(diff.removed || []).map((x) => esc(x.label)).join(", ") || "—"}</div>
          <div style="color:#f59e0b;margin-top:4px"><b>✎ Changed (${(diff.changed || []).length}):</b> ${(diff.changed || []).map((x) => `${esc(x.label)} (${esc(x.oldIp)}→${esc(x.newIp)})`).join(", ") || "—"}</div>
        `;
      } catch (e) { out.textContent = "❌ " + trMsg(e.message); }
    };
    rng?.addEventListener("input", loadSnap);
    if (snaps.length) loadSnap();
  }

  function openPathTracerModal() {
    const nodes = window.LanMapApp?.getData?.()?.nodes || window.TOPOLOGY_DATA?.nodes || window.__lanmapTopology?.nodes || [];
    const opts = nodes.map((n) => `<option value="${esc(n.id)}">${esc(n.label || n.id)}${n.ip ? ` (${esc(n.ip)})` : ""}</option>`).join("");
    const m = openModal("v42-pt-modal", `📡 ${esc(t("v42PathTracer", "Visual Path & Hop Tracer"))}`, `
      <div class="v24-row">
        <select id="v42-pt-a" style="flex:1">${opts}</select>
        <span>→</span>
        <select id="v42-pt-b" style="flex:1">${opts}</select>
        <button type="button" class="btn xs primary" id="v42-pt-go">📡 ${esc(t("v47TraceBtn", "Trace"))}</button>
      </div>
      <div class="v24-row">
        <input id="v42-pt-ext" type="text" placeholder="${esc(t("v47ExtTracePh", "Or external traceroute (e.g. 1.1.1.1)"))}" style="flex:1" />
        <button type="button" class="btn xs" id="v42-pt-ext-go">🌐 ${esc(t("v47ExtTraceBtn", "External Trace"))}</button>
      </div>
      <div id="v42-pt-out" class="hint">${esc(t("v47PtHint", "Pick two topology nodes or enter an external IP/domain."))}</div>
    `);
    const out = m.querySelector("#v42-pt-out");
    m.querySelector("#v42-pt-go")?.addEventListener("click", async () => {
      out.textContent = t("v47TracingMsg", "Tracing…");
      const res = await fetchJson("/api/v42/path-trace", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ fromId: m.querySelector("#v42-pt-a").value, toId: m.querySelector("#v42-pt-b").value }) });
      out.innerHTML = res.reachable
        ? `<div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center">${(res.hops || []).map((h, i) => `${i ? "<span>→</span>" : ""}<span class="badge ok">${esc(h.label)}</span>`).join("")}</div>`
        : `<div style="color:#f59e0b">${esc(t("v47PtNoPath", "No connected L2/L3 edge path found between those nodes."))}</div>`;
    });
    m.querySelector("#v42-pt-ext-go")?.addEventListener("click", async () => {
      out.textContent = t("v47RunningTraceMsg", "Running traceroute…");
      const res = await fetchJson("/api/v42/path-trace", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ externalHost: m.querySelector("#v42-pt-ext").value.trim() }) });
      out.innerHTML = (res.hops || []).map((h) => `<div style="font-size:12px">Hop ${h.hop}: <code>${esc(h.ip)}</code> (${esc(h.ms)} ms)</div>`).join("") || `<div class="hint">${esc(res.error || t("v47PtNoHops", "No hops returned."))}</div>`;
    });
  }

  async function openDiscoveryInboxModal() {
    const d = await fetchJson("/api/v42/inbox");
    const items = d.items || [];
    const svgI = (n, sz = 14) => (window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon(n, sz, true) : "");
    const m = openModal("v42-inbox-modal", `${svgI("inbox", 15)} ${esc(t("v42InboxTitle", "Discovered Devices Inbox"))} (${items.length})`, items.length ? items.map((it) => `
      <div style="display:flex;justify-content:space-between;align-items:center;padding:6px 8px;border:1px solid var(--border);border-radius:8px;font-size:12px">
        <span><b>${esc(it.ip)}</b> · <code>${esc(it.mac)}</code></span>
        <button type="button" class="btn xs v42-inb-ign" data-k="${esc(it.mac)}">✕ ${esc(t("v47IgnoreBtn", "Ignore"))}</button>
      </div>
    `).join("") : `<div class="hint" style="display:flex;align-items:center;gap:6px">${svgI("check", 14)}<span>${esc(t("v42InboxEmpty", "No unplaced LAN devices waiting in the inbox!"))}</span></div>`);
    m.querySelectorAll(".v42-inb-ign").forEach((b) => b.addEventListener("click", async () => {
      await fetchJson("/api/v42/inbox/ignore", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ key: b.dataset.k }) });
      openDiscoveryInboxModal();
    }));
  }

  // Wi-Fi Coverage Heatmap Overlay (SVG rings over AP / router nodes)
  let _wifiHeatOn = false;
  function toggleWifiHeatmap() {
    _wifiHeatOn = !_wifiHeatOn;
    if (_wifiHeatOn && document.getElementById("map-view")?.classList.contains("hidden")) {
      document.getElementById("tab-map")?.click();
    }
    const vizSel = document.getElementById("viz-overlay");
    if (vizSel) {
      vizSel.value = _wifiHeatOn ? "wifi" : "none";
      vizSel.dispatchEvent(new Event("change", { bubbles: true }));
    }
    const svg = document.getElementById("svg") || document.querySelector("#map-wrap svg, svg#canvas, svg#network-svg");
    const old = document.getElementById("v42-wifi-heat-layer");
    if (old) old.remove();
    const btn = document.getElementById("v42-btn-wifi");
    if (btn) btn.classList.toggle("active", _wifiHeatOn);
    if (!_wifiHeatOn || !svg) return;
    const vp = document.getElementById("viewport") || svg.querySelector("g#viewport, g.viewport, g") || svg;
    const g = document.createElementNS("http://www.w3.org/2000/svg", "g");
    g.id = "v42-wifi-heat-layer";
    g.setAttribute("pointer-events", "none");
    const nodes = window.LanMapApp?.getData?.()?.nodes || window.TOPOLOGY_DATA?.nodes || window.__lanmapTopology?.nodes || [];
    nodes.filter((n) => ["ap", "wifi", "router", "mesh"].includes(String(n.category || "").toLowerCase()) || /ap|wifi|unifi|eap|deco|orbi|aimesh/i.test(String(n.label || ""))).forEach((n) => {
      const cx = Number(n.x || 0) + 75, cy = Number(n.y || 0) + 32;
      [[260, "rgba(56,189,248,0.08)", "#38bdf8"], [165, "rgba(34,197,94,0.12)", "#22c55e"], [85, "rgba(34,197,94,0.18)", "#4ade80"]].forEach(([r, fill, stroke]) => {
        const c = document.createElementNS("http://www.w3.org/2000/svg", "circle");
        c.setAttribute("cx", cx); c.setAttribute("cy", cy); c.setAttribute("r", r);
        c.setAttribute("fill", fill); c.setAttribute("stroke", stroke); c.setAttribute("stroke-opacity", "0.35"); c.setAttribute("stroke-dasharray", "5 4");
        g.appendChild(c);
      });
    });
    vp.insertBefore(g, vp.firstChild);
  }

  // NOC Wallboard / TV Kiosk Auto-Rotate Mode (Full Polish)
  const WB_CFG_KEY = "lanmap_wallboard_cfg_v1";
  const WB_ALL_VIEWS = [
    { id: "tab-map", labelKey: "v54WbMap", fb: "Map" },
    { id: "tab-stats", labelKey: "v54WbStats", fb: "Stats" },
    { id: "tab-audit", labelKey: "v54WbAudit", fb: "Audit" },
    { id: "tab-rack", labelKey: "v54WbRack", fb: "Rack" },
    { id: "auto-mon", labelKey: "v55WbAutoTitle", fb: "Automation Monitor" },
    { id: "iso3d", labelKey: "v54WbIso3d", fb: "Isometric 3D" },
  ];
  let _wbTimer = null;
  let _wbClockTimer = null;
  let _wbBurnTimer = null;
  let _wbEscHandler = null;
  let _wbScrollRaf = 0;
  let _wbScrollDelay = 0;

  function stopWbAutoScroll() {
    if (_wbScrollDelay) { clearTimeout(_wbScrollDelay); _wbScrollDelay = 0; }
    if (_wbScrollRaf) { cancelAnimationFrame(_wbScrollRaf); _wbScrollRaf = 0; }
  }

  function startWbAutoScroll(viewId, intervalSec, isPausedFn) {
    stopWbAutoScroll();
    const map = {
      "tab-rack": "rack-view",
      "tab-stats": "stats-view",
      "tab-audit": "audit-view",
      "tab-flows": "flows-view",
    };
    const cid = map[viewId];
    if (!cid) return;
    const el = document.getElementById(cid);
    if (!el) return;
    el.scrollTop = 0;
    let userInterrupted = false;
    const onUserScroll = () => { userInterrupted = true; };
    el.addEventListener("wheel", onUserScroll, { passive: true, once: true });
    el.addEventListener("touchstart", onUserScroll, { passive: true, once: true });

    _wbScrollDelay = setTimeout(() => {
      const maxScroll = Math.max(0, el.scrollHeight - el.clientHeight);
      if (maxScroll < 30 || userInterrupted) return;
      const holdTopMs = 2200;
      const holdBotMs = 2200;
      const scrollMs = Math.max(3500, (intervalSec * 1000) - holdTopMs - holdBotMs);
      let elapsed = 0;
      let lastTs = performance.now();
      const tick = (now) => {
        if (userInterrupted || !document.body.classList.contains("ln-wallboard-active")) {
          _wbScrollRaf = 0;
          return;
        }
        const dt = Math.min(100, now - lastTs);
        lastTs = now;
        if (!isPausedFn()) {
          elapsed += dt;
          if (elapsed > holdTopMs) {
            const p = Math.min(1, (elapsed - holdTopMs) / scrollMs);
            // Smooth ease-in-out
            const eased = p < 0.5 ? 2 * p * p : 1 - Math.pow(-2 * p + 2, 2) / 2;
            el.scrollTop = Math.round(eased * maxScroll);
          }
        }
        if (elapsed < holdTopMs + scrollMs + 200) {
          _wbScrollRaf = requestAnimationFrame(tick);
        } else {
          _wbScrollRaf = 0;
        }
      };
      _wbScrollRaf = requestAnimationFrame(tick);
    }, 900);
  }

  function loadWbCfg() {
    const def = { views: ["tab-map", "iso3d", "tab-stats", "tab-audit", "tab-rack"], intervalSec: 20, burnIn: true, site: "all", cycleSites: false };
    try {
      const saved = JSON.parse(localStorage.getItem(WB_CFG_KEY) || "null");
      if (saved && Array.isArray(saved.views) && saved.views.length) {
        const validIds = new Set(WB_ALL_VIEWS.map((v) => v.id));
        const filtered = saved.views.filter((v) => validIds.has(v));
        return { ...def, ...saved, views: filtered.length ? filtered : def.views, intervalSec: Math.max(5, Math.min(300, Number(saved.intervalSec) || 20)) };
      }
    } catch (_) {}
    return def;
  }

  function saveWbCfg(cfg) {
    try { localStorage.setItem(WB_CFG_KEY, JSON.stringify(cfg)); } catch (_) {}
  }

  function getWbSites() {
    const nodes = window.LanMapApp?.getData?.()?.nodes || [];
    return Array.from(new Set(nodes.map((n) => String(n.site || "").trim()).filter(Boolean))).sort();
  }

  function applyWbSite(siteVal) {
    const s = siteVal || "all";
    const fs = document.getElementById("filter-site");
    if (fs && fs.value !== s && [...fs.options].some((o) => o.value === s)) {
      fs.value = s;
      fs.dispatchEvent(new Event("change"));
    }
    const wbs = document.getElementById("wb-site-select");
    if (wbs && wbs.value !== s && [...wbs.options].some((o) => o.value === s)) wbs.value = s;
  }

  function markUnconfiguredWallboardCards() {
    const isWb = document.body.classList.contains("wallboard-mode") || document.body.classList.contains("ln-wallboard-active");
    ["audit-grid", "stats-grid"].forEach((gid) => {
      const grid = document.getElementById(gid);
      if (!grid) return;
      grid.querySelectorAll(":scope > .stats-chart-card").forEach((card) => {
        if (!isWb) { card.classList.remove("wb-unconfigured-card"); return; }
        const badges = Array.from(card.querySelectorAll(".badge")).map((b) => (b.textContent || "").toLowerCase());
        const notCfgBadge = badges.some((txt) => /not configured|ei määritetty|disabled|pois käytöstä|0\/0|0 rules|0 entries/.test(txt));
        const hasData = card.querySelectorAll("tbody tr, .event-row, .v24-power-stat, .stat-big, svg, canvas, .aimesh-jump").length > 0;
        const hasInputs = card.querySelectorAll("input, select, textarea").length > 0;
        const emptyHint = !hasData && /(no .* recorded|not configured|configure .* in settings|click .* to|arm decoy|no .* yet|ei .* vielä|waiting for)/i.test(card.textContent || "");
        const hide = notCfgBadge || emptyHint || (hasInputs && !hasData);
        card.classList.toggle("wb-unconfigured-card", hide);
      });
    });
  }

  function activateWbView(viewId, siteVal) {
    if (siteVal) applyWbSite(siteVal);
    if (viewId !== "auto-mon") window.LanMapV55?.closeAutoMonitorSlide?.();
    if (viewId === "auto-mon") {
      window.LanMapV50?.closeIsometricSlide?.();
      window.LanMapV55?.openAutoMonitorSlide?.();
      return;
    }
    if (viewId === "iso3d") {
      window.LanMapV50?.openIsometricSlide?.({ site: siteVal || "all" });
      return;
    }
    window.LanMapV50?.closeIsometricSlide?.();
    document.getElementById(viewId)?.click();
    if (viewId === "tab-audit" || viewId === "tab-stats") setTimeout(markUnconfiguredWallboardCards, 350);
  }

  function toggleWallboardMode(forceStart = false) {
    const isActive = Boolean(_wbTimer || document.getElementById("v42-wb-hud"));
    if (isActive && !forceStart) {
      if (_wbTimer) clearInterval(_wbTimer);
      if (_wbClockTimer) clearInterval(_wbClockTimer);
      if (_wbBurnTimer) clearInterval(_wbBurnTimer);
      _wbTimer = _wbClockTimer = _wbBurnTimer = null;
      stopWbAutoScroll();
      if (_wbEscHandler) { document.removeEventListener("keydown", _wbEscHandler); _wbEscHandler = null; }
      window.LanMapV50?.closeIsometricSlide?.();
      window.LanMapV55?.closeAutoMonitorSlide?.();
      document.getElementById("v42-wb-hud")?.remove();
      document.getElementById("v42-wb-prefs")?.remove();
      document.body.classList.remove("ln-wallboard-active");
      try { if (document.fullscreenElement) document.exitFullscreen(); } catch (_) {}
      return;
    }
    if (isActive) return;

    if (!document.getElementById("v42-wb-kiosk-css")) {
      const st = document.createElement("style");
      st.id = "v42-wb-kiosk-css";
      st.textContent = "body.ln-wallboard-active #wallboard-bar{display:none!important}";
      document.head.appendChild(st);
    }

    const cfg = loadWbCfg();
    const qs = new URLSearchParams(window.location.search);
    if (qs.get("interval")) cfg.intervalSec = Math.max(5, Math.min(300, Number(qs.get("interval")) || cfg.intervalSec));
    if (qs.get("site")) cfg.site = qs.get("site");
    if (qs.get("views")) {
      const qv = qs.get("views").split(",").map((s) => s.trim()).filter((v) => WB_ALL_VIEWS.some((x) => x.id === v));
      if (qv.length) cfg.views = qv;
    }

    try { document.documentElement.requestFullscreen?.(); } catch (_) {}
    document.body.classList.add("ln-wallboard-active");

    let idx = 0;
    let siteIdx = 0;
    let paused = false;
    let countdown = cfg.intervalSec;
    const allSites = getWbSites();

    const hud = document.createElement("div");
    hud.id = "v42-wb-hud";
    hud.style.cssText = [
      "position:fixed;bottom:14px;left:50%;transform:translateX(-50%);z-index:9995;",
      "background:var(--panel,#0f172a);border:1px solid var(--accent,#38bdf8);color:var(--text,#e2e8f0);",
      "padding:7px 14px;border-radius:999px;font-size:12px;display:flex;gap:10px;align-items:center;",
      "flex-wrap:wrap;max-width:94vw;box-shadow:0 12px 32px rgba(0,0,0,.45);transition:transform .6s ease",
    ].join("");
    const siteSelectHtml = allSites.length > 0
      ? `<select id="v42-wb-site" class="btn xs" style="max-width:130px;padding:3px 8px;background:var(--surface,#1e293b);color:var(--text,#e2e8f0);border:1px solid var(--border,#334155);border-radius:6px"><option value="all">${esc(t("v54WbSiteAll", "All Sites"))}</option>${allSites.map((s) => `<option value="${esc(s)}" ${cfg.site === s ? "selected" : ""}>${esc(s)}</option>`).join("")}</select>`
      : "";
    hud.innerHTML = `
      <span style="font-weight:700;color:var(--accent,#38bdf8);display:inline-flex;align-items:center">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("monitor", 15) : ""}${esc(t("v54WbTitle", "NOC Wallboard"))}</span>
      ${siteSelectHtml}
      <span id="v42-wb-view" class="badge" style="font-weight:600"></span>
      <span id="v42-wb-health" style="font-size:11.5px;color:var(--muted)"></span>
      <span id="v42-wb-clock" style="font-family:ui-monospace,Consolas,monospace;font-weight:700;font-size:12px"></span>
      <span style="display:inline-flex;gap:4px;align-items:center">
        <button type="button" class="btn xs" id="v42-wb-prev" title="${esc(t("v54WbPrev", "Previous View"))}">◀</button>
        <button type="button" class="btn xs" id="v42-wb-pause" title="${esc(t("v54WbPause", "Pause / Resume"))}">⏸</button>
        <button type="button" class="btn xs" id="v42-wb-next" title="${esc(t("v54WbNext", "Next View"))}">▶</button>
        <button type="button" class="btn xs" id="v42-wb-cfg" title="${esc(t("v54WbSettings", "Wallboard Presets"))}">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("settings", 14, true) : "⚙"}</button>
        <button type="button" class="btn xs" id="v42-wb-link" title="${esc(t("v54WbCopyLink", "Copy Kiosk URL"))}">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("link", 14, true) : "🔗"}</button>
        <button type="button" class="btn xs danger" id="v42-wb-stop">✕ ${esc(t("v54WbExit", "Exit"))}</button>
      </span>
    `;
    document.body.appendChild(hud);

    const updateHudStatus = () => {
      const curId = cfg.views[idx % cfg.views.length] || "tab-map";
      const meta = WB_ALL_VIEWS.find((v) => v.id === curId);
      const vEl = hud.querySelector("#v42-wb-view");
      if (vEl) vEl.textContent = `${meta ? t(meta.labelKey, meta.fb) : curId} · ${paused ? "⏸" : `${countdown}s`}`;
      const cEl = hud.querySelector("#v42-wb-clock");
      if (cEl) cEl.textContent = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
      const hEl = hud.querySelector("#v42-wb-health");
      if (hEl) {
        const allNodes = window.LanMapApp?.getData?.()?.nodes || [];
        const nodes = cfg.site && cfg.site !== "all" ? allNodes.filter((n) => String(n.site || "").trim() === cfg.site) : allNodes;
        const up = nodes.filter((n) => n.online === true).length;
        const critDown = nodes.filter((n) => n.critical && n.online === false).length;
        hEl.innerHTML = critDown > 0
          ? `<span style="color:#ef4444;font-weight:700">⚠ ${critDown} ${esc(t("v54WbCritDown", "critical offline"))}</span> · ${up}/${nodes.length}`
          : `<span style="color:#22c55e">●</span> ${up}/${nodes.length} ${esc(t("onlineWord", "online"))}`;
      }
    };

    const stepView = (delta) => {
      const nextIdx = (idx + delta + cfg.views.length) % cfg.views.length;
      if (cfg.cycleSites && allSites.length > 1 && delta > 0 && nextIdx === 0) {
        siteIdx = (siteIdx + 1) % allSites.length;
        cfg.site = allSites[siteIdx];
        const sel = hud.querySelector("#v42-wb-site");
        if (sel) sel.value = cfg.site;
      }
      idx = nextIdx;
      countdown = cfg.intervalSec;
      activateWbView(cfg.views[idx], cfg.site);
      startWbAutoScroll(cfg.views[idx], cfg.intervalSec, () => paused);
      updateHudStatus();
    };

    hud.querySelector("#v42-wb-site")?.addEventListener("change", (ev) => {
      cfg.site = ev.target.value || "all";
      saveWbCfg(cfg);
      activateWbView(cfg.views[idx % cfg.views.length], cfg.site);
      updateHudStatus();
    });
    hud.querySelector("#v42-wb-prev")?.addEventListener("click", () => stepView(-1));
    hud.querySelector("#v42-wb-next")?.addEventListener("click", () => stepView(1));
    hud.querySelector("#v42-wb-pause")?.addEventListener("click", (ev) => {
      paused = !paused;
      ev.currentTarget.textContent = paused ? "▶" : "⏸";
      updateHudStatus();
    });
    hud.querySelector("#v42-wb-stop")?.addEventListener("click", () => toggleWallboardMode(false));
    hud.querySelector("#v42-wb-link")?.addEventListener("click", (ev) => {
      const siteQ = cfg.site && cfg.site !== "all" ? `&site=${encodeURIComponent(cfg.site)}` : "";
      const u = `${window.location.origin}${window.location.pathname}?wallboard=1&interval=${cfg.intervalSec}&views=${encodeURIComponent(cfg.views.join(","))}${siteQ}`;
      navigator.clipboard?.writeText(u).catch(() => {});
      const b = ev.currentTarget;
      const o = b.textContent;
      b.textContent = "✓";
      setTimeout(() => { b.textContent = o; }, 1400);
    });
    hud.querySelector("#v42-wb-cfg")?.addEventListener("click", () => {
      const existing = document.getElementById("v42-wb-prefs");
      if (existing) { existing.remove(); return; }
      const pop = document.createElement("div");
      pop.id = "v42-wb-prefs";
      pop.style.cssText = "position:fixed;bottom:62px;left:50%;transform:translateX(-50%);z-index:9996;background:var(--panel,#0f172a);border:1px solid var(--border,#334155);color:var(--text,#e2e8f0);padding:12px 14px;border-radius:12px;min-width:280px;box-shadow:0 16px 40px rgba(0,0,0,.55);font-size:12px";
      pop.innerHTML = `
        <div style="font-weight:700;margin-bottom:8px;display:flex;align-items:center;gap:6px;color:var(--text,#e2e8f0)">
          <span style="color:var(--accent,#38bdf8);display:inline-flex">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("settings", 15, true) : "⚙"}</span>
          <span>${esc(t("v54WbSettings", "Wallboard Presets"))}</span>
        </div>
        <div style="display:flex;flex-direction:column;gap:6px;margin-bottom:10px">
          ${WB_ALL_VIEWS.map((v) => `<label class="check-row" style="display:flex;align-items:center;gap:8px;cursor:pointer;color:var(--text,#e2e8f0)"><input type="checkbox" class="wb-v-chk" value="${v.id}" ${cfg.views.includes(v.id) ? "checked" : ""} style="accent-color:var(--accent,#38bdf8)"/><span>${esc(t(v.labelKey, v.fb))}</span></label>`).join("")}
        </div>
        ${allSites.length > 1 ? `<label class="check-row" style="display:flex;align-items:center;gap:8px;margin-bottom:10px;cursor:pointer;color:var(--text,#e2e8f0)"><input type="checkbox" id="wb-cycle-sites" ${cfg.cycleSites ? "checked" : ""} style="accent-color:var(--accent,#38bdf8)"/><span>${esc(t("v54WbCycleSites", "Auto-cycle Sites"))}</span></label>` : ""}
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:10px">
          <span style="color:var(--text,#e2e8f0)">${esc(t("v54WbInterval", "Rotate every (sec)"))}</span>
          <select id="wb-int-sel" style="width:92px;padding:4px 8px;border-radius:6px;background:var(--surface,#1e293b);color:var(--text,#e2e8f0);border:1px solid var(--border,#334155);font-size:12px">
            ${[10, 15, 20, 30, 45, 60].map((s) => `<option value="${s}" ${cfg.intervalSec === s ? "selected" : ""}>${s}s</option>`).join("")}
          </select>
        </div>
        <div style="display:flex;justify-content:flex-end;gap:6px">
          <button type="button" class="btn xs primary" id="wb-prefs-save">${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      `;
      document.body.appendChild(pop);
      pop.querySelector("#wb-prefs-save")?.addEventListener("click", () => {
        const chosen = Array.from(pop.querySelectorAll(".wb-v-chk:checked")).map((c) => c.value);
        if (chosen.length) cfg.views = chosen;
        cfg.intervalSec = Number(pop.querySelector("#wb-int-sel")?.value || 20);
        const csEl = pop.querySelector("#wb-cycle-sites");
        if (csEl) cfg.cycleSites = Boolean(csEl.checked);
        countdown = cfg.intervalSec;
        idx = 0;
        saveWbCfg(cfg);
        pop.remove();
        activateWbView(cfg.views[0], cfg.site);
        updateHudStatus();
      });
    });

    _wbEscHandler = (e) => { if (e.key === "Escape") toggleWallboardMode(false); };
    document.addEventListener("keydown", _wbEscHandler);

    activateWbView(cfg.views[0], cfg.site);
    startWbAutoScroll(cfg.views[0], cfg.intervalSec, () => paused);
    updateHudStatus();
    _wbClockTimer = setInterval(() => {
      if (!paused) {
        countdown -= 1;
        if (countdown <= 0) stepView(1);
      }
      updateHudStatus();
    }, 1000);
    _wbTimer = _wbClockTimer;

    // Subtle OLED burn-in pixel shift every 60s
    let shiftIdx = 0;
    const shifts = [[0, 0], [2, -1], [-2, 1], [1, 2], [-1, -2]];
    _wbBurnTimer = setInterval(() => {
      shiftIdx = (shiftIdx + 1) % shifts.length;
      const [dx, dy] = shifts[shiftIdx];
      hud.style.transform = `translate(calc(-50% + ${dx}px), ${dy}px)`;
    }, 60000);
  }

  function mountKioskSettingsPanel() {
    const card = document.getElementById("settings-wan-wallboard-card");
    if (!card) return;
    let box = document.getElementById("v42-kiosk-settings-box");
    if (!box) {
      box = document.createElement("div");
      box.id = "v42-kiosk-settings-box";
      box.style.cssText = "margin-top:12px;padding-top:12px;border-top:1px solid var(--border,#334155)";
      const saveRow = card.querySelector("#btn-save-integrations")?.parentElement;
      if (saveRow) card.insertBefore(box, saveRow);
      else card.appendChild(box);
    }
    const cfg = loadWbCfg();
    const sites = getWbSites();
    box.innerHTML = `
      <div style="font-weight:700;font-size:13px;margin-bottom:6px;display:flex;align-items:center;gap:6px">
        ${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("monitor", 15) : ""}
        <span>${esc(t("v54WbSettings", "Wallboard Presets"))} (Kiosk TV)</span>
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:10px 16px;margin-bottom:10px">
        ${WB_ALL_VIEWS.map((v) => `<label class="check-row" style="font-size:12.5px"><input type="checkbox" class="v42-set-wb-chk" value="${v.id}" ${cfg.views.includes(v.id) ? "checked" : ""}/> ${esc(t(v.labelKey, v.fb))}</label>`).join("")}
      </div>
      <div class="row-2" style="margin-bottom:8px">
        <div class="field">
          <label>${esc(t("v54WbInterval", "Rotate every (sec)"))}</label>
          <select id="v42-set-wb-int">
            ${[10, 15, 20, 30, 45, 60].map((s) => `<option value="${s}" ${cfg.intervalSec === s ? "selected" : ""}>${s}s</option>`).join("")}
          </select>
        </div>
        <div class="field">
          <label>${esc(t("v50IsoSiteTip", "Filter by Site"))}</label>
          <select id="v42-set-wb-site">
            <option value="all">${esc(t("v54WbSiteAll", "All Sites"))}</option>
            ${sites.map((s) => `<option value="${esc(s)}" ${cfg.site === s ? "selected" : ""}>${esc(s)}</option>`).join("")}
          </select>
        </div>
      </div>
      ${sites.length > 1 ? `<label class="check-row" style="margin-bottom:10px;font-size:12.5px"><input type="checkbox" id="v42-set-wb-cycle-sites" ${cfg.cycleSites ? "checked" : ""}/> ${esc(t("v54WbCycleSites", "Auto-cycle Sites"))}</label>` : ""}
      <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center">
        <button type="button" class="btn xs primary" id="v42-set-wb-launch">📺 ${esc(t("v54WbTitle", "NOC Wallboard"))}</button>
        <button type="button" class="btn xs" id="v42-set-wb-copy">🔗 ${esc(t("v54WbCopyLink", "Copy Kiosk URL"))}</button>
      </div>
    `;
    const persist = () => {
      const c = loadWbCfg();
      const chosen = Array.from(box.querySelectorAll(".v42-set-wb-chk:checked")).map((el) => el.value);
      if (chosen.length) c.views = chosen;
      c.intervalSec = Number(box.querySelector("#v42-set-wb-int")?.value || 20);
      c.site = box.querySelector("#v42-set-wb-site")?.value || "all";
      const cs = box.querySelector("#v42-set-wb-cycle-sites");
      if (cs) c.cycleSites = Boolean(cs.checked);
      saveWbCfg(c);
    };
    box.querySelectorAll("input, select").forEach((el) => el.addEventListener("change", persist));
    box.querySelector("#v42-set-wb-launch")?.addEventListener("click", () => { persist(); toggleWallboardMode(true); });
    box.querySelector("#v42-set-wb-copy")?.addEventListener("click", (ev) => {
      persist();
      const c = loadWbCfg();
      const siteQ = c.site && c.site !== "all" ? `&site=${encodeURIComponent(c.site)}` : "";
      const u = `${window.location.origin}${window.location.pathname}?wallboard=1&interval=${c.intervalSec}&views=${encodeURIComponent(c.views.join(","))}${siteQ}`;
      navigator.clipboard?.writeText(u).catch(() => {});
      const b = ev.currentTarget;
      const o = b.textContent;
      b.textContent = "✓";
      setTimeout(() => { b.textContent = o; }, 1400);
    });
  }

  // Auto-launch Wallboard Kiosk if ?wallboard=1 is in URL
  if (new URLSearchParams(window.location.search).get("wallboard") === "1") {
    setTimeout(() => toggleWallboardMode(true), 1200);
  }

  function mountMapToolsMenu() {
    const existing = document.getElementById("v42-tools-btn");
    if (existing) {
      existing.textContent = "🧭 " + t("v42ToolsBtn", "Tools");
      existing.title = t("v42ToolsTip", "NOC Tools: Time-Travel, Path Tracer, Wi-Fi Heatmap, Inbox & Wallboard");
      return;
    }
    const anchor = document.getElementById("btn-auth-lock") || document.getElementById("btn-help-menu") || document.querySelector(".topbar-actions");
    if (!anchor) return;
    const btn = document.createElement("button");
    btn.id = "v42-tools-btn";
    btn.type = "button";
    btn.className = "btn";
    btn.textContent = "🧭 " + t("v42ToolsBtn", "Tools");
    btn.title = t("v42ToolsTip", "NOC Tools: Time-Travel, Path Tracer, Wi-Fi Heatmap, Inbox & Wallboard");
    btn.addEventListener("click", () => {
      const m = openModal("v42-tools-modal", `🧭 ${esc(t("v42ToolsTitle", "NOC Visibility & Diagnostics Tools"))}`, `
        <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:10px">
          <button type="button" class="btn" id="v42-m-tt" style="justify-content:flex-start;padding:10px">🕰️ ${esc(t("v42TimeTravel", "Topology Time-Travel"))}</button>
          <button type="button" class="btn" id="v42-m-pt" style="justify-content:flex-start;padding:10px">📡 ${esc(t("v42PathTracer", "Visual Path & Hop Tracer"))}</button>
          <button type="button" class="btn" id="v42-m-wifi" style="justify-content:flex-start;padding:10px">📶 ${esc(t("v42WifiHeat", "Toggle Wi-Fi Heatmap"))} (${_wifiHeatOn ? "ON" : "OFF"})</button>
          <button type="button" class="btn" id="v42-m-inb" style="justify-content:flex-start;padding:10px;display:inline-flex;align-items:center;gap:6px">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("inbox", 14, true) : ""}${esc(t("v42InboxTitle", "Discovered Devices Inbox"))}</button>
          <button type="button" class="btn" id="v42-m-wb" style="justify-content:flex-start;padding:10px">📺 ${esc(t("v42Wallboard", "NOC Wallboard TV Mode"))}</button>
          <button type="button" class="btn" id="v43-m-risers" style="justify-content:flex-start;padding:10px">🏢 ${esc(t("v43RisersTitle", "Multi-Floor & Multi-Building Riser Links"))}</button>
          <button type="button" class="btn" id="v43-m-mobile" style="justify-content:flex-start;padding:10px">📱 ${esc(t("v43OpenMobile", "Open Mobile View"))}</button>
          <button type="button" class="btn" id="v44-m-chaos" style="justify-content:flex-start;padding:10px">✂️ ${esc(t("v44ChaosTitle", "Chaos / Failover Simulator (Click to Cut Cable)"))}</button>
          <a href="/api/v44/compliance-pack" download class="btn" style="justify-content:flex-start;padding:10px;text-decoration:none">📦 ${esc(t("v44CompPackBtn", "Compliance & MSP Audit Pack (ZIP)"))}</a>
          <button type="button" class="btn" id="v45-m-ai" style="justify-content:flex-start;padding:10px">🤖 ${esc(t("v45AiModalTitle", "Local AI / Ollama NOC Copilot"))}</button>
        </div>
      `);
      const close = () => m.classList.remove("open");
      m.querySelector("#v42-m-tt")?.addEventListener("click", () => { close(); openTimeTravelModal(); });
      m.querySelector("#v42-m-pt")?.addEventListener("click", () => { close(); openPathTracerModal(); });
      m.querySelector("#v42-m-wifi")?.addEventListener("click", () => { close(); toggleWifiHeatmap(); });
      m.querySelector("#v42-m-inb")?.addEventListener("click", () => { close(); openDiscoveryInboxModal(); });
      m.querySelector("#v42-m-wb")?.addEventListener("click", () => { close(); toggleWallboardMode(); });
      m.querySelector("#v43-m-risers")?.addEventListener("click", () => { close(); window.LanMapV43?.openRisersModal?.(); });
      m.querySelector("#v43-m-mobile")?.addEventListener("click", () => { close(); window.LanMapV43?.openMobileQuickActions?.(); });
      m.querySelector("#v44-m-chaos")?.addEventListener("click", () => { close(); window.LanMapV44?.openChaosModal?.(); });
      m.querySelector("#v45-m-ai")?.addEventListener("click", () => { close(); window.LanMapV45?.openAiCopilotModal?.(); });
    });
    if (anchor.classList.contains("topbar-actions")) anchor.appendChild(btn);
    else anchor.parentElement.insertBefore(btn, anchor);
  }

  // ── 7. Clickable Module / Feature Dependency Chips & GUI Polish ──────────
  const MODULE_DEPS = {
    "settings-v39-diff-card": [{ key: "v42DepGitCfg", label: "Git Config Backup", cat: "backups", cardId: "settings-v36-git-backup-card" }],
    "settings-v40-selfheal-card": [{ key: "v42DepAnsible", label: "Ansible", cat: "automation", cardId: "settings-v30-ansible-card" }, { key: "v42DepPlugs", label: "Smart Plugs", cat: "smarthome" }],
    "settings-v37-quick-actions-card": [{ key: "v42DepSrvDckPve", label: "Servers / Docker / Proxmox", cat: "servers" }],
    "settings-v35-oidc-card": [{ key: "v42DepLogin2fa", label: "Private Login Gate & 2FA", cat: "security", cardId: "settings-v37-require-login-card" }],
    "settings-v37-totp-card": [{ key: "v42DepLoginGate", label: "Private Login Gate", cat: "security", cardId: "settings-v37-require-login-card" }],
    "settings-v40-maint-card": [{ key: "v42DepAlertSla", label: "Alert Routing & SLA", cat: "backups", cardId: "settings-v38-alerts-card" }],
    "settings-v39-lldp-card": [{ key: "v42DepSnmpSw", label: "SNMP & Switches", cat: "switches" }],
    "settings-v38-agent-card": [{ key: "v42DepDiscNet", label: "Discovery & Networks", cat: "discovery" }],
    "v41-backup-audit-card": [{ key: "v42DepGitBkp", label: "Git Backup", cat: "backups", cardId: "settings-v36-git-backup-card" }, { key: "v42DepGdrive", label: "Google Drive", cat: "backups", cardId: "settings-gdrive-card" }, { key: "v42DepTruenas", label: "TrueNAS", cat: "servers", cardId: "settings-truenas-card" }],
    "v41-power-cost-card": [{ key: "v42DepRack", label: "Rack Designer", tab: "tab-rack" }, { key: "v42DepPlugs", label: "Smart Plugs", cat: "smarthome" }, { key: "v33CatAutomation", label: "Automation & Power", cat: "automation", cardId: "settings-v41-power-card" }],
    "v42-docker-card": [{ key: "v42DepDckSrv", label: "Docker / Servers", cat: "servers" }],
    "v40-advisor-card": [{ key: "v42DepSsl", label: "SSL Watchtower", tab: "tab-audit", scroll: "domains-certs" }, { key: "v42DepArp", label: "ARP Guard", scroll: "v42-arp-card" }],
    "v25-vpn-card": [{ key: "v26CatNetwork", label: "Routers & Modems", cat: "network", cardId: "settings-v35-vpn-card" }],
    "v24-truenas-apps-card": [{ key: "v42DepTruenas", label: "TrueNAS", cat: "servers", cardId: "settings-truenas-card" }],
    "v29-zfs-card": [{ key: "v42DepTruenas", label: "TrueNAS", cat: "servers", cardId: "settings-truenas-card" }],
    "v24-containers-card": [{ key: "v42DepDckSrv", label: "Docker / Servers", cat: "servers" }],
    "v28-dnsblocker-card": [{ key: "v34CatDns", label: "DNS & Ad-Blocking", cat: "dns", cardId: "settings-dnsblocker-card" }],
    "v30-rmm-card": [{ key: "v33CatRmm", label: "MSP & RMM", cat: "rmm", cardId: "settings-v30-rmm-card" }],
    "v30-ansible-card": [{ key: "v42DepAnsible", label: "Ansible", cat: "automation", cardId: "settings-v30-ansible-card" }],
    "v25-sla-card": [{ key: "v42SpeedTitle", label: "WAN Speedtest", tab: "tab-stats", scroll: "v42-speed-card" }],
    "v24-expiry-card": [{ key: "v40AssetsTitle", label: "MSP Hardware Asset Register", cat: "rmm", cardId: "settings-v40-assets-card" }, { key: "v42DepSsl", label: "Domains & SSL", tab: "tab-audit", scroll: "domains-certs" }],
    "v25-vlan-card": [{ key: "v42DepSnmpSw", label: "SNMP & Switches", cat: "switches" }],
    "v29-portdiff-card": [{ key: "v42DepDiscNet", label: "Discovery & Networks", cat: "discovery" }],
    "v42-arp-card": [{ key: "v42DepDiscNet", label: "Discovery & Networks", cat: "discovery" }],
    "v44-net-intel-card": [{ key: "v26CatNetwork", label: "Routers & Modems", cat: "network" }, { key: "v26CatSecurity", label: "Security & API", cat: "security" }],
    "v44-config-drift-card": [{ key: "v42DepSnmpSw", label: "SNMP & Switches", cat: "switches" }, { key: "v42DepAlertSla", label: "Alert Routing & SLA", cat: "backups" }],
    "v45-proxy-card": [{ key: "v42DepDckSrv", label: "Docker / Servers", cat: "servers" }],
    "v45-watchdog-card": [{ key: "v42DepFlowsTab", label: "Flows Tab", tab: "tab-flows" }, { key: "v42DepAlertSla", label: "Alert Routing & SLA", cat: "backups" }],
    "v45-shutdown-card": [{ key: "v42DepPlugs", label: "Smart Plugs & UPS", cat: "smarthome" }],
    "v46-cve-card": [{ key: "v42DepDiscNet", label: "Discovery & Networks", cat: "discovery" }, { key: "v26CatSecurity", label: "Security & API", cat: "security" }],
    "v46-canary-card": [{ key: "v26CatSecurity", label: "Security & API", cat: "security" }],
    "v48-tickets-card": [{ key: "v33CatRmm", label: "MSP & RMM", cat: "rmm" }],
    "v49-postmortem-card": [{ key: "v42DepFlowsTab", label: "Flows Tab", tab: "tab-flows" }],
    "v50-prusa-card": [{ key: "v26CatServers", label: "Servers & Printers", cat: "servers" }],
    "v50-cloud-card": [{ key: "v26CatCloud", label: "Cloud & AWS/Azure/GCP", cat: "cloud" }],
    "v51-ai-card": [{ key: "v45CatAi", label: "Local AI & Copilot", cat: "ai" }],
    "v52-isp-sla-card": [{ key: "v26CatNetwork", label: "Routers & Modems", cat: "network" }],
    "v54-netbrain-card": [{ key: "v45CatAi", label: "Local AI & Copilot", cat: "ai" }, { key: "v42DepDiscNet", label: "Discovery & Networks", cat: "discovery" }],
    "v55-multiwan-card": [{ key: "v26CatNetwork", label: "Routers & Modems", cat: "network" }],
    "v59-dnsbl-audit-card": [{ key: "v26CatSecurity", label: "Security & API", cat: "security" }, { key: "v26CatNetwork", label: "Routers & Modems", cat: "network" }],
    "v59-net-intel-audit-card": [{ key: "v42DepSnmpSw", label: "SNMP & Switches", cat: "switches" }, { key: "v42DepFlowsTab", label: "Flows Tab", tab: "tab-flows" }],
    "v46-smart-card": [{ key: "v26CatServers", label: "Servers & NAS", cat: "servers" }],
    "v46-cam-card": [{ key: "v26CatServers", label: "Servers & Cameras", cat: "servers" }],
    "v46-ipv6-card": [{ key: "v42DepDiscNet", label: "Discovery & Networks", cat: "discovery" }],
    "v46-fed-card": [{ key: "v26CatSecurity", label: "Multi-Site Federation", cat: "security" }],
    "v47-poe-card": [{ key: "v42DepSnmpSw", label: "SNMP & Switches", cat: "switches" }],
    "v47-ping-card": [{ key: "v26CatNetwork", label: "Routers & Modems", cat: "network" }],
    "v47-itil-card": [{ key: "v33CatRmm", label: "MSP & RMM", cat: "rmm" }],
    "v47-blame-card": [{ key: "v42DepSnmpSw", label: "SNMP & Switches", cat: "switches" }],
    "v48-presence-card": [{ key: "v42DepDiscNet", label: "Discovery & Networks", cat: "discovery" }],
    "v48-spot-card": [{ key: "v33CatAutomation", label: "Automation & Power", cat: "automation" }],
    "v48-ssl-card": [{ key: "v26CatSecurity", label: "Security & API", cat: "security" }],
    "v48-wifi-card": [{ key: "v26CatSwitches", label: "Switches & Wi-Fi APs", cat: "switches" }],
    "v52-netflow-card": [{ key: "v26CatNetwork", label: "Routers & Modems", cat: "network" }],
    "v52-env-card": [{ key: "v26CatServers", label: "Servers & iLO", cat: "servers" }],
    "v52-power-bus-card": [{ key: "v33CatAutomation", label: "Automation & Power", cat: "automation" }],
    "v60-storm-card": [{ key: "v42DepSnmpSw", label: "SNMP & Switches", cat: "switches" }],
  };

  function isDepActive(d) {
    if (d.tab) return true; // built-in tab (Flows, Rack, Stats) is always available
    if (d.cardId) {
      const target = document.getElementById(d.cardId);
      if (target && target.querySelector(".badge.ok")) return true;
      return false;
    }
    if (d.scroll) {
      const target = document.getElementById(d.scroll) || document.querySelector(`[data-stats-id="${d.scroll}"]`);
      return Boolean(target);
    }
    if (d.cat) {
      const cards = document.querySelectorAll(`#settings-view .settings-card[data-v26-cat="${d.cat}"], #settings-view .settings-card[data-settings-cat="${d.cat}"]`);
      for (const c of cards) {
        if (c.querySelector(".badge.ok")) return true;
      }
    }
    return false;
  }

  function mountDependencyChips(force = false) {
    for (const [cardId, deps] of Object.entries(MODULE_DEPS)) {
      const card = document.getElementById(cardId);
      if (!card) continue;
      const existing = card.querySelector(".v42-dep-bar");
      if (existing) {
        if (!force) continue;
        existing.remove();
      }
      const head = card.querySelector(".settings-card-head, .v24-head");
      if (!head) continue;
      const bar = document.createElement("div");
      bar.className = "v42-dep-bar";
      bar.style.cssText = "display:flex;align-items:center;gap:5px;flex-wrap:wrap;margin:-2px 0 8px;font-size:10.5px;color:var(--muted)";
      const linkIco = window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("link", 12, false) : "";
      const cleanLbl = (raw) => String(raw || "").replace(/^\s*(?:[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}\u{2300}-\u{23FF}\u{2139}][\uFE0F\u200D]?)+\s*/u, "");
      bar.innerHTML = `<span style="display:inline-flex;align-items:center">${linkIco}${esc(t("v42DepsLbl", "Links"))}:</span>` + deps.map((d, i) => {
        const active = isDepActive(d);
        const st = active
          ? "cursor:pointer;font-size:10px;padding:1px 7px;border-radius:999px;background:rgba(34,197,94,.12);border:1px solid rgba(34,197,94,.5);color:#22c55e;font-weight:600;display:inline-flex;align-items:center;gap:3px"
          : "cursor:pointer;font-size:10px;padding:1px 7px;border-radius:999px;background:transparent;border:1px dashed var(--border);color:var(--muted);font-weight:500;display:inline-flex;align-items:center;gap:3px";
        return `<button type="button" class="v42-dep-link" data-idx="${i}" style="${st}">${active ? "●" : "○"} ${esc(cleanLbl(t(d.key, d.label)))} ↗</button>`;
      }).join("");
      bar.querySelectorAll(".v42-dep-link").forEach((btn) => {
        btn.addEventListener("click", () => {
          const d = deps[Number(btn.dataset.idx)];
          const scrollEl = (s) => document.getElementById(s) || document.querySelector(`[data-stats-id="${s}"]`);
          if (d.tab && d.scroll) { document.getElementById(d.tab)?.click(); setTimeout(() => scrollEl(d.scroll)?.scrollIntoView({ behavior: "smooth", block: "center" }), 140); }
          else if (d.tab) document.getElementById(d.tab)?.click();
          else if (d.cat) { document.getElementById("tab-settings")?.click(); setTimeout(() => window._openSettingsCategory?.(d.cat), 60); }
          else if (d.scroll) scrollEl(d.scroll)?.scrollIntoView({ behavior: "smooth", block: "center" });
          else if (d.scroll) (document.getElementById(d.scroll) || document.querySelector(`[data-stats-id="${d.scroll}"]`))?.scrollIntoView({ behavior: "smooth", block: "center" });
        });
      });
      head.insertAdjacentElement("afterend", bar);
    }
  }

  function refreshAll() {
    mountMapToolsMenu();
    renderSslCard();
    renderArpGuardCard();
    renderSpeedCard();
    renderDockerMapCard();
    renderRunbooksCard();
    setTimeout(() => mountDependencyChips(true), 450);
  }

  window.LanMapV42 = {
    refreshLanguage: refreshAll,
    openTimeTravelModal,
    openPathTracerModal,
    openDiscoveryInboxModal,
    toggleWifiHeatmap,
    toggleWallboardMode,
    mountDependencyChips,
  };

  function boot() {
    setTimeout(mountMapToolsMenu, 350);
    refreshAll();
    setTimeout(mountDependencyChips, 900);
    setTimeout(mountKioskSettingsPanel, 600);
    document.getElementById("tab-stats")?.addEventListener("click", () => { refreshAll(); setTimeout(markUnconfiguredWallboardCards, 350); });
    document.getElementById("tab-audit")?.addEventListener("click", () => setTimeout(() => { mountDependencyChips(true); markUnconfiguredWallboardCards(); }, 250));
    new MutationObserver(() => markUnconfiguredWallboardCards()).observe(document.body, { attributes: true, attributeFilter: ["class"] });
    document.getElementById("tab-flows")?.addEventListener("click", () => setTimeout(() => mountDependencyChips(true), 250));
    document.getElementById("tab-settings")?.addEventListener("click", () => setTimeout(() => { mountDependencyChips(true); mountKioskSettingsPanel(); }, 250));
    ["stats-grid", "audit-grid"].forEach((gid) => {
      const g = document.getElementById(gid);
      if (g) new MutationObserver(() => mountDependencyChips(false)).observe(g, { childList: true });
    });
    document.addEventListener("keydown", (e) => { if (e.key === "Escape" && _wbTimer) toggleWallboardMode(); });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
