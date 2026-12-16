/* LAN NOC v4.9 — Phase 8 Spectrum, Presence, Energy, Crypto, CMDB, Post-Mortem & Audio Intelligence:
 * 1. Wi-Fi Channel Congestion & Neighbor AP Radar (Stats / Tools)
 * 2. Family / Presence & Screen-Time Dashboard (Tools / Stats)
 * 3. Real-Time Electricity Spot-Price Rack Cost Tracker (Stats)
 * 4. SSL/TLS & SSH Weak-Cipher / Expired-Key Scanner (Audit)
 * 5. NetBox / Snipe-IT Two-Way CMDB Sync (Settings → MSP & RMM)
 * 6. Automated Incident Post-Mortem Generator (Audit & Tools)
 * 7. NOC Audio / Voice Alerts & Wallboard Kiosk Chimes (Settings → Alerts & Wallboard)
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

  // ── 7. Web Audio API Synthesized Chimes + TTS Voice Alerts ────────────────

  let _audioCfg = null;

  function isQuietNow(cfg) {
    if (!cfg || !cfg.quietStart || !cfg.quietEnd) return false;
    const now = new Date();
    const cur = now.getHours() * 60 + now.getMinutes();
    const [sh, sm] = String(cfg.quietStart).split(":").map(Number);
    const [eh, em] = String(cfg.quietEnd).split(":").map(Number);
    const s = (sh || 0) * 60 + (sm || 0);
    const e = (eh || 0) * 60 + (em || 0);
    return s <= e ? (cur >= s && cur < e) : (cur >= s || cur < e);
  }

  function playChime(kind = "alert", force = false) {
    const cfg = _audioCfg || { enabled: true, chimesEnabled: true, volume: 0.6 };
    if (!force && (!cfg.enabled || !cfg.chimesEnabled || isQuietNow(cfg))) return;
    try {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return;
      const ctx = new AC();
      const gain = ctx.createGain();
      gain.gain.value = Math.max(0.05, Math.min(1, Number(cfg.volume ?? 0.6))) * 0.25;
      gain.connect(ctx.destination);
      const seq = kind === "critical" ? [880, 660, 880] : (kind === "recovery" ? [523, 659, 784] : [660, 880]);
      seq.forEach((freq, i) => {
        const osc = ctx.createOscillator();
        osc.type = kind === "critical" ? "sawtooth" : "sine";
        osc.frequency.value = freq;
        osc.connect(gain);
        const t0 = ctx.currentTime + i * 0.16;
        osc.start(t0);
        osc.stop(t0 + 0.14);
      });
    } catch (_) {}
  }

  function speakAlert(text, force = false) {
    const cfg = _audioCfg || {};
    if (!force && (!cfg.enabled || !cfg.ttsEnabled || isQuietNow(cfg))) return;
    try {
      if (!("speechSynthesis" in window)) return;
      const u = new SpeechSynthesisUtterance(String(text || "LAN NOC alert"));
      u.volume = Math.max(0.1, Math.min(1, Number(cfg.volume ?? 0.6)));
      window.speechSynthesis.cancel();
      window.speechSynthesis.speak(u);
    } catch (_) {}
  }

  // ── 1. Wi-Fi Channel Congestion & Neighbor AP Radar (Stats) ───────────────

  async function mountWifiRadarCard() {
    const card = ensureCard("stats-grid", "v49-wifi-radar-card");
    if (!card) return;
    let d = { aps: [], channels24: [], channels5: [], bestChannel24: 1, bestChannel5: 36, apCount: 0, source: "" };
    try { d = await fetchJson("/api/v49/wifi-radar"); } catch (_) {}
    const max24 = Math.max(100, ...(d.channels24 || []).map((c) => Number(c.score || 0)));
    const bars24 = (d.channels24 || []).map((c) => {
      const pct = Math.min(100, Math.round((Number(c.score || 0) / max24) * 100));
      const col = c.ch === d.bestChannel24 ? "#22c55e" : (pct > 65 ? "#ef4444" : (pct > 30 ? "#f59e0b" : "#38bdf8"));
      return `<div style="flex:1;display:flex;flex-direction:column;align-items:center;gap:2px" title="Ch ${c.ch}: ${c.score}">
        <div style="width:100%;height:48px;display:flex;align-items:flex-end;background:rgba(148,163,184,.1);border-radius:4px;overflow:hidden">
          <div style="width:100%;height:${Math.max(4, pct)}%;background:${col}"></div>
        </div>
        <span style="font-size:9.5px;color:${c.ch === d.bestChannel24 ? "#22c55e;font-weight:700" : "var(--muted)"}">${c.ch}</span>
      </div>`;
    }).join("");
    const apRows = (d.aps || []).slice(0, 8).map((a) => `
      <div style="display:flex;justify-content:space-between;gap:6px;padding:3px 0;border-bottom:1px solid var(--border);font-size:11px">
        <span><b>${esc(a.ssid)}</b> <span class="hint">(${esc(a.band)} · Ch ${a.channel})</span></span>
        <span class="badge">${a.signalPct}%</span>
      </div>
    `).join("");
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>📡 ${esc(t("v49WifiTitle", "Wi-Fi Channel Congestion Radar"))}</h3>
        <button type="button" class="btn xs" id="v49-wifi-ref">↻</button>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:8px;font-size:11.5px;align-items:center">
        <span class="badge" style="color:#22c55e;border-color:#22c55e;display:inline-flex;align-items:center;gap:4px">${window.LanMapIcons?.svg?.("wifi", 12) || ""} ${esc(t("v49WifiBest24", "Best 2.4 GHz"))}: Ch ${d.bestChannel24}</span>
        <span class="badge" style="color:#38bdf8;border-color:#38bdf8;display:inline-flex;align-items:center;gap:4px">${window.LanMapIcons?.svg?.("wifi", 12) || ""} ${esc(t("v49WifiBest5", "Best 5 GHz"))}: Ch ${d.bestChannel5}</span>
        ${d.source && d.source !== "no_wifi_nic" ? `<span class="badge" style="font-size:10px">${esc(d.source.replace("host_nic", "NIC").replace("unifi", "UniFi").replace("router_ap", "Router/AP"))}</span>` : ""}
        <span class="hint" style="margin-left:auto">${d.apCount} APs</span>
      </div>
      <div style="display:flex;gap:3px;align-items:flex-end;margin-bottom:8px">${bars24}</div>
      <div style="max-height:130px;overflow:auto">${apRows || `<div class="hint">${esc(t("v49WifiNoNic", "No local Wi-Fi adapter or UniFi / Router radio telemetry detected yet."))}</div>`}</div>
    `;
    card.querySelector("#v49-wifi-ref")?.addEventListener("click", mountWifiRadarCard);
  }

  // ── 2. Family / Presence & Screen-Time Dashboard (Stats) ──────────────────

  async function mountPresenceCard() {
    const card = ensureCard("stats-grid", "v49-presence-card");
    if (!card) return;
    let d = { homeCount: 0, totalCount: 0, members: [], events: [] };
    try { d = await fetchJson("/api/v49/presence"); } catch (_) {}
    const rows = (d.members || []).map((m) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 0;border-bottom:1px solid var(--border);font-size:11.5px">
        <span>
          <b style="color:${m.isHome ? "#22c55e" : "#94a3b8"}">●</b>
          <b>${esc(m.name)}</b> <span class="hint">${esc(m.device)} (${esc(m.ip || m.mac)})</span>
        </span>
        <div style="display:flex;align-items:center;gap:5px">
          <span class="badge">${m.minutesToday || 0}m</span>
          <button type="button" class="btn xs v49-pr-pause" data-id="${esc(m.id)}" data-paused="${m.paused ? "1" : "0"}">${m.paused ? "▶" : "⏸"}</button>
          <button type="button" class="btn xs v49-pr-del" data-id="${esc(m.id)}">✕</button>
        </div>
      </div>
    `).join("");
    const evs = (d.events || []).slice(0, 4).map((e) => `<div class="hint" style="font-size:10.5px">${esc(e.ts)} · ${esc(e.name)} ${e.event === "arrived" ? "🏠 arrived" : "🚪 departed"}</div>`).join("");
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>🏠 ${esc(t("v49PresTitle", "Family / Presence & Screen-Time"))} <span class="badge">${d.homeCount}/${d.totalCount}</span></h3>
        <div style="display:flex;gap:4px">
          <button type="button" class="btn xs primary" id="v49-pr-add">＋</button>
          <button type="button" class="btn xs" id="v49-pr-ref">↻</button>
        </div>
      </div>
      <div style="max-height:140px;overflow:auto;margin-bottom:6px">${rows || `<div class="hint">${esc(t("v49PresEmpty", "Add a phone/laptop IP or MAC to track arrival, departure, screen-time & parental pause."))}</div>`}</div>
      ${evs}
    `;
    card.querySelector("#v49-pr-ref")?.addEventListener("click", mountPresenceCard);
    card.querySelector("#v49-pr-add")?.addEventListener("click", async () => {
      const name = window.prompt(t("v49PresPromptName", "Person / Member name:"), "");
      if (!name) return;
      const ip = window.prompt(t("v49PresPromptIp", "Device IP (optional if MAC set):"), "") || "";
      const mac = window.prompt(t("v49PresPromptMac", "Device MAC (optional if IP set):"), "") || "";
      const haWebhookUrl = window.prompt(t("v49PresPromptHa", "Home Assistant Webhook URL (optional):"), "") || "";
      await fetchJson("/api/v49/presence/members", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ name, device: "Phone", ip, mac, haWebhookUrl }) });
      mountPresenceCard();
    });
    card.querySelectorAll(".v49-pr-pause").forEach((b) => {
      b.addEventListener("click", async () => {
        await fetchJson("/api/v49/presence/pause", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id, paused: b.dataset.paused !== "1" }) });
        mountPresenceCard();
      });
    });
    card.querySelectorAll(".v49-pr-del").forEach((b) => {
      b.addEventListener("click", async () => {
        await fetchJson("/api/v49/presence/members", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ deleteId: b.dataset.id }) });
        mountPresenceCard();
      });
    });
  }

  // ── 3. Real-Time Electricity Spot-Price Rack Cost Tracker (Stats) ─────────

  async function mountSpotPriceCard() {
    const card = ensureCard("stats-grid", "v49-spot-price-card");
    if (!card) return;
    let d = null;
    try { d = await fetchJson("/api/v49/spot-price"); } catch (_) { return; }
    const hours = d.hours || [];
    const maxC = Math.max(15, ...hours.map((h) => Number(h.totalCents || 0)));
    const bars = hours.map((h) => {
      const pct = Math.min(100, Math.round((Number(h.totalCents || 0) / maxC) * 100));
      const isNow = h.hour === d.currentHour;
      const col = isNow ? "#38bdf8" : (h.totalCents >= (d.config?.spikeThresholdCents || 25) ? "#ef4444" : "#22c55e");
      return `<div style="flex:1;height:44px;display:flex;align-items:flex-end;background:rgba(148,163,184,.08);border-radius:2px" title="${String(h.hour).padStart(2, "0")}:00 — ${h.totalCents} c/kWh">
        <div style="width:100%;height:${Math.max(4, pct)}%;background:${col};opacity:${isNow ? "1" : "0.75"}"></div>
      </div>`;
    }).join("");
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>⚡ ${esc(t("v49SpotTitle", "Electricity Spot-Price Rack Cost"))}</h3>
        <div style="display:flex;align-items:center;gap:4px">
          <select id="v49-sp-reg" style="padding:2px 5px;font-size:11px">
            ${["FI", "SE1", "SE2", "SE3", "SE4", "NO1", "NO2", "DK1", "DK2", "EE", "LV", "LT"].map((r) => `<option value="${r}" ${d.config?.region === r ? "selected" : ""}>${r}</option>`).join("")}
          </select>
          <button type="button" class="btn xs" id="v49-sp-ref">↻</button>
        </div>
      </div>
      <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:6px;text-align:center;margin-bottom:8px">
        <div style="padding:5px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v49SpotNow", "Now"))}</div><b style="color:${d.isSpike ? "#ef4444" : "#22c55e"}">${d.currentTotalCents} c</b></div>
        <div style="padding:5px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v49SpotToday", "Today"))}</div><b>€${d.eurToday}</b></div>
        <div style="padding:5px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v49SpotMonth", "Est/Mo"))}</div><b style="color:#38bdf8">€${d.eurMonthEst}</b></div>
        <div style="padding:5px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v41PwrLoad", "Load"))}</div><b>${d.totalWatts}W</b></div>
      </div>
      <div style="display:flex;gap:2px;align-items:flex-end;margin-bottom:4px">${bars}</div>
      <div class="hint" style="font-size:10.5px">${esc(d.source)} · ${esc(t("v49SpotSpike", "Spike alert"))} ≥ ${d.config?.spikeThresholdCents || 25} c/kWh ${d.isSpike ? "🚨" : "✓"}</div>
    `;
    card.querySelector("#v49-sp-ref")?.addEventListener("click", mountSpotPriceCard);
    card.querySelector("#v49-sp-reg")?.addEventListener("change", async (e) => {
      await fetchJson("/api/v49/spot-price/config", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ region: e.target.value }) });
      mountSpotPriceCard();
    });
  }

  // ── 4. SSL/TLS & SSH Weak-Cipher / Expired-Key Scanner (Audit) ────────────

  async function mountCryptoAuditCard() {
    const card = ensureCard("audit-grid", "v49-crypto-audit-card");
    if (!card) return;
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>🔐 ${esc(t("v49CryptoTitle", "SSL/TLS & SSH Weak-Cipher Scanner"))}</h3>
        <button type="button" class="btn xs primary" id="v49-cr-scan">🔍 ${esc(t("v49CryptoScanBtn", "Scan Now"))}</button>
      </div>
      <div id="v49-cr-body" class="hint" style="font-size:11.5px">${esc(t("v49CryptoHint", "Inspect HTTPS & SSH endpoints for TLS 1.0/1.1, weak ciphers, and deprecated ssh-rsa / KEX algorithms."))}</div>
    `;
    const runScan = async () => {
      const body = card.querySelector("#v49-cr-body");
      body.textContent = "Scanning TLS & SSH endpoints…";
      try {
        const d = await fetchJson("/api/v49/crypto-audit");
        const gCol = d.weakCount === 0 ? "#22c55e" : "#f59e0b";
        const rows = (d.findings || []).map((f) => `
          <div style="display:flex;justify-content:space-between;gap:6px;padding:4px 0;border-bottom:1px solid var(--border);font-size:11px">
            <span><b>${esc(f.host)}</b> <span class="badge">${esc(f.proto)}</span> <span class="hint">${esc(f.version)}</span></span>
            <span style="color:${f.ok ? "#22c55e" : "#ef4444"};font-weight:700">${esc(f.grade)} ${f.issues?.length ? `· ${esc(f.issues[0])}` : "✓"}</span>
          </div>
        `).join("");
        body.innerHTML = `
          <div style="margin-bottom:6px"><span class="badge" style="color:${gCol};border-color:${gCol};font-weight:700">Grade ${esc(d.grade)}</span> <span class="hint">${d.checkedCount} endpoints · ${d.weakCount} weak</span></div>
          <div style="max-height:170px;overflow:auto">${rows || `<div class="hint">No reachable TLS/SSH endpoints discovered yet.</div>`}</div>
        `;
      } catch (e) { body.textContent = e.message; }
    };
    card.querySelector("#v49-cr-scan")?.addEventListener("click", runScan);
  }

  // ── 6. Automated Incident Post-Mortem Generator (Audit) ───────────────────

  async function mountPostMortemCard() {
    const card = ensureCard("audit-grid", "v49-postmortem-card");
    if (!card) return;
    let list = [];
    try { const r = await fetchJson("/api/v49/postmortem/list"); list = r.postmortems || []; } catch (_) {}
    const rows = list.slice(0, 6).map((pm, idx) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 0;border-bottom:1px solid var(--border);font-size:11.5px">
        <span><b>${esc(pm.title)}</b> <span class="hint">(${esc(pm.device)} · ${pm.durationMin}m · SLA -${pm.slaImpactPct}%)</span></span>
        <div style="display:flex;gap:4px">
          <button type="button" class="btn xs v49-pm-md" data-idx="${idx}">⬇ MD</button>
          <button type="button" class="btn xs v49-pm-html" data-idx="${idx}">🖨️ PDF</button>
        </div>
      </div>
    `).join("");
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>📝 ${esc(t("v49PmTitle", "Automated Incident Post-Mortem Generator"))}</h3>
        <button type="button" class="btn xs primary" id="v49-pm-gen">✨ ${esc(t("v49PmGenBtn", "Generate"))}</button>
      </div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:6px">
        <input id="v49-pm-title" type="text" placeholder="${esc(t("v49PmTitlePh", "Incident title (e.g. WAN Outage)"))}" style="flex:1;min-width:140px;font-size:11.5px" />
        <input id="v49-pm-node" type="text" placeholder="${esc(t("v49PmNodePh", "Device / IP"))}" style="width:110px;font-size:11.5px" />
        <input id="v49-pm-dur" type="number" min="1" value="15" style="width:62px;font-size:11.5px" title="Duration (min)" />
        <label style="font-size:11px;display:inline-flex;align-items:center;gap:3px"><input type="checkbox" id="v49-pm-ai" /> Ollama AI</label>
      </div>
      <div style="max-height:150px;overflow:auto">${rows || `<div class="hint">${esc(t("v49PmEmpty", "Generate a Markdown or printable PDF post-mortem with timeline, blast radius, and SLA impact."))}</div>`}</div>
    `;
    card.querySelector("#v49-pm-gen")?.addEventListener("click", async () => {
      await fetchJson("/api/v49/postmortem/generate", {
        method: "POST",
        headers: adminHeaders(),
        body: JSON.stringify({
          title: card.querySelector("#v49-pm-title").value || "Network Outage Post-Mortem",
          nodeId: card.querySelector("#v49-pm-node").value || "",
          durationMin: Number(card.querySelector("#v49-pm-dur").value || 15),
          useOllama: card.querySelector("#v49-pm-ai").checked,
        }),
      });
      mountPostMortemCard();
    });
    card.querySelectorAll(".v49-pm-md").forEach((b) => {
      b.addEventListener("click", () => {
        const pm = list[Number(b.dataset.idx)];
        if (!pm) return;
        const blob = new Blob([pm.markdown || ""], { type: "text/markdown;charset=utf-8" });
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = `${pm.id || "postmortem"}.md`;
        a.click();
      });
    });
    card.querySelectorAll(".v49-pm-html").forEach((b) => {
      b.addEventListener("click", () => {
        const pm = list[Number(b.dataset.idx)];
        if (!pm) return;
        const w = window.open("", "_blank");
        if (w) { w.document.write(pm.html || ""); w.document.close(); setTimeout(() => w.print(), 250); }
      });
    });
  }

  // ── 5. NetBox / Snipe-IT Two-Way CMDB Sync (Settings → rmm) ──────────────

  function mountCmdbCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid || document.getElementById("settings-v49-cmdb-card")) return;
    const card = document.createElement("div");
    card.id = "settings-v49-cmdb-card";
    card.className = "settings-card";
    card.dataset.v26Cat = "rmm";
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🗄️ ${esc(t("v49CmdbTitle", "NetBox / Snipe-IT Two-Way CMDB Sync"))}</h3>
        <button type="button" class="btn xs" id="v49-cm-test">🔌 ${esc(t("v48TestConn", "Test Connection"))}</button>
      </div>
      <p class="hint" style="margin:0 0 8px">${esc(t("v49CmdbDesc", "Sync racks, devices, IPAM prefixes, VLANs, and cable book traces with NetBox or Snipe-IT."))}</p>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px">
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
          <span>CMDB</span>
          <select id="v49-cm-prov"><option value="netbox">NetBox</option><option value="snipeit">Snipe-IT</option></select>
        </label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
          <span>Base URL</span>
          <input id="v49-cm-url" type="text" placeholder="https://netbox.local" />
        </label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
          <span>API Token</span>
          <input id="v49-cm-tok" type="password" placeholder="••••••••" />
        </label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
          <span>Site Slug</span>
          <input id="v49-cm-site" type="text" placeholder="default" />
        </label>
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:8px;font-size:11.5px">
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v49-cm-en" /> ${esc(t("v48Enabled", "Enabled"))}</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v49-cm-racks" checked /> Racks</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v49-cm-dev" checked /> Devices</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v49-cm-ipam" checked /> IPAM/VLAN</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v49-cm-cab" checked /> Cables</label>
      </div>
      <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">
        <button type="button" class="btn xs primary" id="v49-cm-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        <button type="button" class="btn xs" id="v49-cm-dry">👁️ ${esc(t("v48DryPreview", "Preview Sync"))}</button>
        <button type="button" class="btn xs" id="v49-cm-sync">🔄 ${esc(t("v48SyncNow", "Sync Now"))}</button>
        <span class="hint" id="v49-cm-status" style="font-size:11px"></span>
      </div>
    `;
    grid.appendChild(card);

    fetchJson("/api/v49/cmdb/config").then((c) => {
      card.querySelector("#v49-cm-en").checked = !!c.enabled;
      card.querySelector("#v49-cm-prov").value = c.provider || "netbox";
      card.querySelector("#v49-cm-url").value = c.baseUrl || "";
      card.querySelector("#v49-cm-tok").placeholder = c.apiTokenMasked || "API Token";
      card.querySelector("#v49-cm-site").value = c.siteSlug || "default";
      card.querySelector("#v49-cm-racks").checked = c.syncRacks !== false;
      card.querySelector("#v49-cm-dev").checked = c.syncDevices !== false;
      card.querySelector("#v49-cm-ipam").checked = c.syncIpam !== false;
      card.querySelector("#v49-cm-cab").checked = c.syncCables !== false;
      if (c.lastSyncSummary) card.querySelector("#v49-cm-status").textContent = c.lastSyncSummary;
    }).catch(() => {});

    card.querySelector("#v49-cm-save")?.addEventListener("click", async () => {
      const st = card.querySelector("#v49-cm-status");
      await fetchJson("/api/v49/cmdb/config", {
        method: "POST", headers: adminHeaders(),
        body: JSON.stringify({
          enabled: card.querySelector("#v49-cm-en").checked,
          provider: card.querySelector("#v49-cm-prov").value,
          baseUrl: card.querySelector("#v49-cm-url").value,
          apiToken: card.querySelector("#v49-cm-tok").value,
          siteSlug: card.querySelector("#v49-cm-site").value,
          syncRacks: card.querySelector("#v49-cm-racks").checked,
          syncDevices: card.querySelector("#v49-cm-dev").checked,
          syncIpam: card.querySelector("#v49-cm-ipam").checked,
          syncCables: card.querySelector("#v49-cm-cab").checked,
        }),
      });
      st.textContent = t("v48SavedOk", "Saved ✓");
    });
    card.querySelector("#v49-cm-test")?.addEventListener("click", async () => {
      const st = card.querySelector("#v49-cm-status");
      try { const r = await fetchJson("/api/v49/cmdb/test", { method: "POST", headers: adminHeaders(), body: "{}" }); st.textContent = `✓ ${r.provider} (${r.version})`; }
      catch (e) { st.textContent = `✕ ${e.message}`; }
    });
    const doSync = async (dryRun) => {
      const st = card.querySelector("#v49-cm-status");
      try { const r = await fetchJson("/api/v49/cmdb/sync", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ dryRun }) }); st.textContent = (dryRun ? "Preview: " : "✓ ") + r.summary; }
      catch (e) { st.textContent = `✕ ${e.message}`; }
    };
    card.querySelector("#v49-cm-dry")?.addEventListener("click", () => doSync(true));
    card.querySelector("#v49-cm-sync")?.addEventListener("click", () => doSync(false));
  }

  // ── 7. NOC Audio / Voice Alerts & Wallboard Chimes (Settings → backups) ──

  function mountAudioCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid || document.getElementById("settings-v49-audio-card")) return;
    const card = document.createElement("div");
    card.id = "settings-v49-audio-card";
    card.className = "settings-card";
    card.dataset.v26Cat = "backups";
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🔊 ${esc(t("v49AudioTitle", "NOC Audio / Voice Alerts & Wallboard Chimes"))}</h3>
        <div style="display:flex;gap:4px">
          <button type="button" class="btn xs" id="v49-au-chime">🔔 ${esc(t("v49AudioTestChime", "Test Chime"))}</button>
          <button type="button" class="btn xs" id="v49-au-tts">🗣️ ${esc(t("v49AudioTestTts", "Test Voice"))}</button>
        </div>
      </div>
      <p class="hint" style="margin:0 0 8px">${esc(t("v49AudioDesc", "Subtle Web Audio chimes and optional Text-to-Speech announcements for outages, recoveries, and Wallboard TV mode with quiet-hours support."))}</p>
      <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:8px;font-size:11.5px">
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v49-au-en" /> ${esc(t("v48Enabled", "Enabled"))}</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v49-au-ch" checked /> ${esc(t("v49AudioChimes", "Chimes"))}</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v49-au-tt" /> ${esc(t("v49AudioTts", "Voice TTS"))}</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v49-au-wb" /> ${esc(t("v49AudioWbOnly", "Wallboard TV only"))}</label>
      </div>
      <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px;margin-bottom:8px">
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px"><span>${esc(t("v49AudioVol", "Volume"))}</span><input id="v49-au-vol" type="range" min="0" max="1" step="0.05" value="0.6" /></label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px"><span>${esc(t("v49AudioQuietFrom", "Quiet From"))}</span><input id="v49-au-qs" type="time" value="22:00" /></label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px"><span>${esc(t("v49AudioQuietTo", "Quiet Until"))}</span><input id="v49-au-qe" type="time" value="07:00" /></label>
      </div>
      <div style="display:flex;gap:6px;align-items:center">
        <button type="button" class="btn xs primary" id="v49-au-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        <span class="hint" id="v49-au-status" style="font-size:11px"></span>
      </div>
    `;
    grid.appendChild(card);

    fetchJson("/api/v49/audio/config").then((c) => {
      _audioCfg = c;
      card.querySelector("#v49-au-en").checked = !!c.enabled;
      card.querySelector("#v49-au-ch").checked = c.chimesEnabled !== false;
      card.querySelector("#v49-au-tt").checked = !!c.ttsEnabled;
      card.querySelector("#v49-au-wb").checked = !!c.wallboardOnly;
      card.querySelector("#v49-au-vol").value = String(c.volume ?? 0.6);
      card.querySelector("#v49-au-qs").value = c.quietStart || "22:00";
      card.querySelector("#v49-au-qe").value = c.quietEnd || "07:00";
    }).catch(() => {});

    card.querySelector("#v49-au-chime")?.addEventListener("click", () => playChime("alert", true));
    card.querySelector("#v49-au-tts")?.addEventListener("click", () => speakAlert("LAN NOC audio alerts are online.", true));
    card.querySelector("#v49-au-save")?.addEventListener("click", async () => {
      const res = await fetchJson("/api/v49/audio/config", {
        method: "POST", headers: adminHeaders(),
        body: JSON.stringify({
          enabled: card.querySelector("#v49-au-en").checked,
          chimesEnabled: card.querySelector("#v49-au-ch").checked,
          ttsEnabled: card.querySelector("#v49-au-tt").checked,
          wallboardOnly: card.querySelector("#v49-au-wb").checked,
          volume: Number(card.querySelector("#v49-au-vol").value || 0.6),
          quietStart: card.querySelector("#v49-au-qs").value || "22:00",
          quietEnd: card.querySelector("#v49-au-qe").value || "07:00",
        }),
      });
      _audioCfg = res;
      card.querySelector("#v49-au-status").textContent = t("v48SavedOk", "Saved ✓");
    });
  }

  function boot() {
    mountCmdbCard();
    mountAudioCard();
    mountWifiRadarCard();
    mountPresenceCard();
    mountSpotPriceCard();
    mountCryptoAuditCard();
    mountPostMortemCard();
    document.getElementById("tab-stats")?.addEventListener("click", () => {
      mountWifiRadarCard();
      mountPresenceCard();
      mountSpotPriceCard();
    });
    document.getElementById("tab-audit")?.addEventListener("click", () => {
      mountCryptoAuditCard();
      mountPostMortemCard();
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 220));
  } else {
    setTimeout(boot, 220);
  }

  window.LanMapV49 = {
    playChime,
    speakAlert,
    refreshStats: () => { mountWifiRadarCard(); mountPresenceCard(); mountSpotPriceCard(); },
    refreshAudit: () => { mountCryptoAuditCard(); mountPostMortemCard(); },
    refreshLanguage: () => { mountWifiRadarCard(); mountPresenceCard(); mountSpotPriceCard(); mountCryptoAuditCard(); mountPostMortemCard(); },
  };
})();
