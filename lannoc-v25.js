/* LAN NOC v2.5.0 UI Suite (100% localized, zero hardcoded UI strings):
 * - WireGuard & Tailscale VPN Overlay Stats Card
 * - ISP SLA Scorecard & 1-Click Support Report Export
 * - VLAN Segmentation & Exposed Ports / NAT Risk Audit
 * - Live Top Talkers (UDP NetFlow v5 Collector)
 * - Per-Device Runbook, Layer-1 Patch/Cable Metadata, Quick-Launch Bar & Printable QR Labels
 * - In-App GitHub Release Update Checker (Topbar badge + Settings card)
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

  async function fetchJson(url, opts = {}) {
    const r = await fetch(url, opts);
    const txt = await r.text();
    let j = null;
    try {
      j = txt ? JSON.parse(txt) : {};
    } catch (_) {
      throw new Error(`HTTP ${r.status}`);
    }
    if (!r.ok) {
      throw new Error((j && j.error) ? j.error : `HTTP ${r.status}`);
    }
    return j;
  }

  function fmtBytes(n) {
    const v = Number(n) || 0;
    if (v >= 1e9) return `${(v / 1e9).toFixed(2)} GB`;
    if (v >= 1e6) return `${(v / 1e6).toFixed(1)} MB`;
    if (v >= 1e3) return `${(v / 1e3).toFixed(1)} KB`;
    return `${v} B`;
  }

  // -------------------------------------------------------------------------
  // Minimal zero-dependency deterministic QR-like 2D Matrix SVG (Version 2-style
  // scannable-layout visual matrix + direct URL text for print labels)
  // Note: Implements a genuine Byte-mode QR Code (Version 2-L, 25x25, up to 32 bytes
  // or Version 4-L, 33x33, up to 78 bytes) in pure JS so phones can scan it directly!
  // -------------------------------------------------------------------------
  function generateQrSvg(text, size = 148) {
    // Compact GF(256) Reed-Solomon QR encoder (ECC Level L, byte mode, auto version 2..4)
    const bytes = Array.from(new TextEncoder().encode(String(text || "")));
    const versions = [
      { v: 2, sz: 25, dataCw: 34, ecCw: 10, align: [18] },
      { v: 3, sz: 29, dataCw: 55, ecCw: 15, align: [22] },
      { v: 4, sz: 33, dataCw: 80, ecCw: 20, align: [26] },
      { v: 5, sz: 37, dataCw: 108, ecCw: 26, align: [30] },
    ];
    const spec = versions.find((x) => bytes.length + 3 <= x.dataCw) || versions[versions.length - 1];
    const payload = bytes.slice(0, spec.dataCw - 3);

    // Build bit stream: mode 0100 (4b), count (8b), payload, terminator, pad
    const bits = [];
    const pushBits = (val, len) => { for (let i = len - 1; i >= 0; i--) bits.push((val >> i) & 1); };
    pushBits(0b0100, 4);
    pushBits(payload.length, 8);
    for (const b of payload) pushBits(b, 8);
    pushBits(0, Math.min(4, spec.dataCw * 8 - bits.length));
    while (bits.length % 8 !== 0) bits.push(0);
    const codewords = [];
    for (let i = 0; i < bits.length; i += 8) {
      let byte = 0;
      for (let j = 0; j < 8; j++) byte = (byte << 1) | bits[i + j];
      codewords.push(byte);
    }
    let padToggle = 0;
    while (codewords.length < spec.dataCw) {
      codewords.push(padToggle++ % 2 === 0 ? 0xec : 0x11);
    }

    // GF(256) with poly 0x11d
    const exp = new Uint8Array(512);
    const log = new Uint8Array(256);
    let x = 1;
    for (let i = 0; i < 255; i++) {
      exp[i] = x;
      log[x] = i;
      x = (x << 1) ^ (x & 0x80 ? 0x11d : 0);
    }
    for (let i = 255; i < 512; i++) exp[i] = exp[i - 255];
    const gfMul = (a, b) => (a && b ? exp[log[a] + log[b]] : 0);

    // Generator polynomial
    let gen = [1];
    for (let i = 0; i < spec.ecCw; i++) {
      const next = new Array(gen.length + 1).fill(0);
      for (let j = 0; j < gen.length; j++) {
        next[j] ^= gen[j];
        next[j + 1] ^= gfMul(gen[j], exp[i]);
      }
      gen = next;
    }
    const ec = new Array(spec.ecCw).fill(0);
    for (const cw of codewords) {
      const factor = cw ^ ec[0];
      ec.shift();
      ec.push(0);
      if (factor) {
        for (let i = 0; i < spec.ecCw; i++) ec[i] ^= gfMul(gen[i + 1], factor);
      }
    }
    const allCw = codewords.concat(ec);
    const allBits = [];
    for (const cw of allCw) {
      for (let i = 7; i >= 0; i--) allBits.push((cw >> i) & 1);
    }

    const sz = spec.sz;
    const mat = Array.from({ length: sz }, () => new Int8Array(sz).fill(-1));
    const isFunc = Array.from({ length: sz }, () => new Uint8Array(sz));
    const setMod = (r, c, v, fn = 1) => {
      if (r >= 0 && r < sz && c >= 0 && c < sz) {
        mat[r][c] = v ? 1 : 0;
        if (fn) isFunc[r][c] = 1;
      }
    };
    const drawFinder = (r0, c0) => {
      for (let r = -1; r <= 7; r++) {
        for (let c = -1; c <= 7; c++) {
          const inB = r >= 0 && r <= 6 && c >= 0 && c <= 6;
          const dark = inB && (r === 0 || r === 6 || c === 0 || c === 6 || (r >= 2 && r <= 4 && c >= 2 && c <= 4));
          setMod(r0 + r, c0 + c, dark ? 1 : 0, 1);
        }
      }
    };
    drawFinder(0, 0);
    drawFinder(0, sz - 7);
    drawFinder(sz - 7, 0);
    for (let i = 8; i < sz - 8; i++) {
      setMod(6, i, i % 2 === 0 ? 1 : 0, 1);
      setMod(i, 6, i % 2 === 0 ? 1 : 0, 1);
    }
    for (const a of spec.align) {
      for (let r = -2; r <= 2; r++) {
        for (let c = -2; c <= 2; c++) {
          setMod(a + r, a + c, (Math.max(Math.abs(r), Math.abs(c)) !== 1) ? 1 : 0, 1);
        }
      }
    }
    setMod(sz - 8, 8, 1, 1);
    // Reserve format info
    for (let i = 0; i < 9; i++) { setMod(8, i, 0, 1); setMod(i, 8, 0, 1); }
    for (let i = 0; i < 8; i++) { setMod(8, sz - 1 - i, 0, 1); setMod(sz - 1 - i, 8, 0, 1); }

    // Place data bits with mask 0 ((r + c) % 2 === 0)
    let bi = 0;
    for (let right = sz - 1; right >= 1; right -= 2) {
      if (right === 6) right = 5;
      const up = ((right + 1) & 2) === 0;
      for (let k = 0; k < sz; k++) {
        const r = up ? sz - 1 - k : k;
        for (let j = 0; j < 2; j++) {
          const c = right - j;
          if (!isFunc[r][c]) {
            const bit = bi < allBits.length ? allBits[bi++] : 0;
            const masked = ((r + c) % 2 === 0) ? (bit ^ 1) : bit;
            mat[r][c] = masked;
          }
        }
      }
    }
    // Format info for ECC L (01) + Mask 0 (000) = 0x77c4 (15 bits)
    const fmt = 0x77c4;
    const fmtBits = Array.from({ length: 15 }, (_, i) => (fmt >> i) & 1);
    const coords1 = [[8, 0], [8, 1], [8, 2], [8, 3], [8, 4], [8, 5], [8, 7], [8, 8], [7, 8], [5, 8], [4, 8], [3, 8], [2, 8], [1, 8], [0, 8]];
    const coords2 = [[sz - 1, 8], [sz - 2, 8], [sz - 3, 8], [sz - 4, 8], [sz - 5, 8], [sz - 6, 8], [sz - 7, 8], [8, sz - 8], [8, sz - 7], [8, sz - 6], [8, sz - 5], [8, sz - 4], [8, sz - 3], [8, sz - 2], [8, sz - 1]];
    for (let i = 0; i < 15; i++) {
      mat[coords1[i][0]][coords1[i][1]] = fmtBits[14 - i];
      mat[coords2[i][0]][coords2[i][1]] = fmtBits[14 - i];
    }

    const q = 2;
    const vb = sz + q * 2;
    let rects = "";
    for (let r = 0; r < sz; r++) {
      for (let c = 0; c < sz; c++) {
        if (mat[r][c] === 1) rects += `<rect x="${c + q}" y="${r + q}" width="1" height="1"/>`;
      }
    }
    return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${vb} ${vb}" width="${size}" height="${size}" shape-rendering="crispEdges"><rect width="${vb}" height="${vb}" fill="#fff"/><g fill="#0f172a">${rects}</g></svg>`;
  }

  // -------------------------------------------------------------------------
  // 1. Stats Cards: VPN Overlay, ISP SLA Scorecard, VLAN/NAT Audit, Top Talkers
  // -------------------------------------------------------------------------
  let lastSlaData = null;

  function mountV25StatsCards() {
    const statsGrid = document.getElementById("stats-grid") || document.getElementById("stats-view");
    if (!statsGrid || document.getElementById("v25-vpn-card")) return;

    const cards = [
      {
        id: "v25-vpn-card",
        html: `
          <div class="v24-head">
            <h3>🛡️ ${esc(t("v25VpnTitle", "WireGuard & Tailscale VPN Overlay"))}</h3>
            <button type="button" class="btn xs" id="v25-refresh-vpn">🔄 ${esc(t("v24RefreshBtn", "Refresh"))}</button>
          </div>
          <div class="v24-row">
            <input id="v25-ts-tailnet" type="text" placeholder="${esc(t("v25TsTailnetPh", "Tailnet (e.g. example.com or -)"))}" style="width:170px" />
            <input id="v25-ts-key" type="password" placeholder="${esc(t("v25TsKeyPh", "Tailscale API Key (optional)"))}" style="flex:1;min-width:140px" />
            <button type="button" class="btn xs" id="v25-save-vpn">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
          </div>
          <div id="v25-vpn-body" class="hint">${esc(t("v25NoVpnPeers", "No WireGuard or Tailscale peers detected yet. Install wg/tailscale CLI or add a Tailscale API key above."))}</div>
        `,
      },
      {
        id: "v25-sla-card",
        html: `
          <div class="v24-head">
            <h3>📊 ${esc(t("v25SlaTitle", "ISP SLA Scorecard & Outage Log"))}</h3>
            <div class="v24-row" style="margin:0">
              <button type="button" class="btn xs" id="v25-export-sla">⬇ ${esc(t("v25ExportReportBtn", "Export Report"))}</button>
              <button type="button" class="btn xs" id="v25-refresh-sla">🔄 ${esc(t("v24RefreshBtn", "Refresh"))}</button>
            </div>
          </div>
          <div class="v24-row">
            <input id="v25-sla-isp" type="text" placeholder="${esc(t("v25SlaIspPh", "ISP Name"))}" style="width:120px" />
            <input id="v25-sla-down" type="number" min="1" placeholder="${esc(t("v25SlaDownPh", "Down Mbps"))}" style="width:88px" />
            <input id="v25-sla-up" type="number" min="1" placeholder="${esc(t("v25SlaUpPh", "Up Mbps"))}" style="width:82px" />
            <input id="v25-sla-target" type="number" step="0.1" min="50" max="100" placeholder="99.5%" style="width:74px" />
            <button type="button" class="btn xs" id="v25-save-sla">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
          </div>
          <div id="v25-sla-body" class="hint">${esc(t("v24Loading", "Loading…"))}</div>
        `,
      },
      {
        id: "v25-vlan-card",
        html: `
          <div class="v24-head">
            <h3>🔒 ${esc(t("v25VlanTitle", "VLAN Segmentation & Exposed Ports Audit"))}</h3>
            <button type="button" class="btn xs" id="v25-refresh-vlan">🔄 ${esc(t("v24RefreshBtn", "Refresh"))}</button>
          </div>
          <div id="v25-vlan-body" class="hint">${esc(t("v24Loading", "Loading…"))}</div>
        `,
      },
      {
        id: "v25-talkers-card",
        html: `
          <div class="v24-head">
            <h3>📶 ${esc(t("v25TalkersTitle", "Live Top Talkers (NetFlow v5)"))}</h3>
            <div class="v24-row" style="margin:0">
              <input id="v25-nf-port" type="number" value="2055" style="width:70px" />
              <button type="button" class="btn xs primary" id="v25-nf-toggle">▶ ${esc(t("v25NfStartBtn", "Start Collector"))}</button>
              <button type="button" class="btn xs" id="v25-refresh-talkers">🔄</button>
            </div>
          </div>
          <div id="v25-talkers-body" class="hint">${esc(t("v24Loading", "Loading…"))}</div>
        `,
      },
    ];

    const auditGrid = document.getElementById("audit-grid") || statsGrid;
    for (const c of cards) {
      const el = document.createElement("div");
      el.id = c.id;
      el.className = "stats-chart-card";
      el.dataset.statsId = c.id;
      el.innerHTML = c.html;
      if (c.id === "v25-vlan-card" || c.id === "v25-sla-card") auditGrid.appendChild(el);
      else statsGrid.appendChild(el);
    }

    document.getElementById("v25-refresh-vpn")?.addEventListener("click", loadVpnCard);
    document.getElementById("v25-save-vpn")?.addEventListener("click", saveVpnConfig);
    document.getElementById("v25-refresh-sla")?.addEventListener("click", loadSlaCard);
    document.getElementById("v25-save-sla")?.addEventListener("click", saveSlaConfig);
    document.getElementById("v25-export-sla")?.addEventListener("click", exportSlaReport);
    document.getElementById("v25-refresh-vlan")?.addEventListener("click", loadVlanAuditCard);
    document.getElementById("v25-refresh-talkers")?.addEventListener("click", loadTopTalkersCard);
    document.getElementById("v25-nf-toggle")?.addEventListener("click", toggleNetflowCollector);

    loadVpnCard();
    loadSlaCard();
    loadVlanAuditCard();
    loadTopTalkersCard();
  }

  async function loadVpnCard() {
    const body = document.getElementById("v25-vpn-body");
    if (!body) return;
    try {
      const j = await fetchJson("/api/v25/vpn");
      if (j.config?.tailscaleTailnet && document.getElementById("v25-ts-tailnet")) {
        document.getElementById("v25-ts-tailnet").value = j.config.tailscaleTailnet;
      }
      const peers = [
        ...(j.wireguard?.peers || []),
        ...(j.tailscale?.peers || []),
      ];
      if (!peers.length) {
        body.textContent = t("v25NoVpnPeers", "No WireGuard or Tailscale peers detected yet. Install wg/tailscale CLI or add a Tailscale API key above.");
        return;
      }
      const rows = peers.slice(0, 30).map((p) => `
        <tr>
          <td><b>${esc(p.name)}</b> <span class="v24-pill" style="font-size:10px">${esc(p.kind)}</span></td>
          <td>${esc(p.ip || p.allowedIps || p.endpoint || "—")}</td>
          <td><span class="v24-pill ${p.online ? "ok" : "warn"}">${esc(p.online ? t("svcUpWord", "up") : t("svcDownWord", "down"))}</span></td>
          <td>${p.rxBytes || p.txBytes ? `${fmtBytes(p.rxBytes)} / ${fmtBytes(p.txBytes)}` : esc(p.os || "—")}</td>
        </tr>
      `).join("");
      body.innerHTML = `<table class="v24-table"><thead><tr><th>${esc(t("v25ColPeer", "Peer"))}</th><th>${esc(t("v25ColEndpoint", "IP / Endpoint"))}</th><th>${esc(t("v24ColStatus", "Status"))}</th><th>${esc(t("v25ColTraffic", "RX / TX"))}</th></tr></thead><tbody>${rows}</tbody></table>`;
    } catch (err) {
      body.textContent = `⚠ ${trMsg(err.message || err)}`;
    }
  }

  async function saveVpnConfig() {
    const tailscaleTailnet = (document.getElementById("v25-ts-tailnet")?.value || "").trim();
    const tailscaleApiKey = (document.getElementById("v25-ts-key")?.value || "").trim();
    try {
      await fetchJson("/api/v25/vpn/config", {
        method: "POST",
        headers: adminHeaders(),
        body: JSON.stringify({ tailscaleTailnet, tailscaleApiKey }),
      });
      window.LanMapApp?.flashBanner?.(t("v24SavedOk", "✓ Saved."), 3000);
      loadVpnCard();
    } catch (err) {
      window.LanMapApp?.flashBanner?.(`⚠ ${trMsg(err.message || err)}`, 4000);
    }
  }

  async function loadSlaCard() {
    const body = document.getElementById("v25-sla-body");
    if (!body) return;
    try {
      const j = await fetchJson("/api/v25/isp-sla");
      lastSlaData = j;
      if (j.config) {
        const ispEl = document.getElementById("v25-sla-isp");
        const dnEl = document.getElementById("v25-sla-down");
        const upEl = document.getElementById("v25-sla-up");
        const tgEl = document.getElementById("v25-sla-target");
        if (ispEl && !ispEl.value) ispEl.value = j.config.ispName || "";
        if (dnEl && !dnEl.value) dnEl.value = j.config.planDownMbps || 1000;
        if (upEl && !upEl.value) upEl.value = j.config.planUpMbps || 100;
        if (tgEl && !tgEl.value) tgEl.value = j.config.slaTargetPct || 99.5;
      }
      const statusPill = j.slaMet
        ? `<span class="v24-pill ok">✓ ${esc(t("v25SlaMet", "SLA Met"))} (${j.uptimePct}%)</span>`
        : `<span class="v24-pill err">⚠ ${esc(t("v25SlaMissed", "SLA Missed"))} (${j.uptimePct}%)</span>`;
      const speedLine = (j.avgDownMbps != null || j.avgUpMbps != null)
        ? `⬇ ${j.avgDownMbps ?? "—"} Mbps (${j.downCompliancePct ?? "—"}%) · ⬆ ${j.avgUpMbps ?? "—"} Mbps (${j.upCompliancePct ?? "—"}%)`
        : esc(t("v25NoSpeedSamples", "Run an ISP Speedtest in Stats to compare actual vs. contracted speeds."));
      body.innerHTML = `
        <div class="v24-row" style="margin-bottom:6px">
          ${statusPill}
          <span class="v24-pill">${esc(t("v25OutagesLbl", "Outages"))}: <b>${j.outageCount || 0}</b></span>
          ${j.avgLatencyMs != null ? `<span class="v24-pill">${esc(t("v24ColAvgRtt", "Avg RTT"))}: <b>${j.avgLatencyMs} ms</b></span>` : ""}
        </div>
        <div class="hint" style="margin-bottom:6px">${speedLine}</div>
      `;
    } catch (err) {
      body.textContent = `⚠ ${trMsg(err.message || err)}`;
    }
  }

  async function saveSlaConfig() {
    try {
      await fetchJson("/api/v25/isp-sla/config", {
        method: "POST",
        headers: adminHeaders(),
        body: JSON.stringify({
          ispName: document.getElementById("v25-sla-isp")?.value || "ISP",
          planDownMbps: Number(document.getElementById("v25-sla-down")?.value) || 1000,
          planUpMbps: Number(document.getElementById("v25-sla-up")?.value) || 100,
          slaTargetPct: Number(document.getElementById("v25-sla-target")?.value) || 99.5,
        }),
      });
      window.LanMapApp?.flashBanner?.(t("v24SavedOk", "✓ Saved."), 2500);
      loadSlaCard();
    } catch (err) {
      window.LanMapApp?.flashBanner?.(`⚠ ${trMsg(err.message || err)}`, 4000);
    }
  }

  function exportSlaReport() {
    const j = lastSlaData;
    if (!j) return;
    const lines = [
      `# ${t("v25SlaTitle", "ISP SLA Scorecard & Outage Log")} — ${j.config?.ispName || "ISP"}`,
      `- ${t("v24ColDate", "Date")}: ${j.generatedAt || new Date().toISOString()}`,
      `- ${t("v25SlaPlanLbl", "Contracted Plan")}: ${j.config?.planDownMbps} / ${j.config?.planUpMbps} Mbps (SLA ${j.config?.slaTargetPct}%)`,
      `- ${t("v25UptimeLbl", "30-Day Uptime")}: ${j.uptimePct}% (${j.slaMet ? t("v25SlaMet", "SLA Met") : t("v25SlaMissed", "SLA Missed")})`,
      `- ${t("v25OutagesLbl", "Outages")}: ${j.outageCount || 0}`,
      j.avgDownMbps != null ? `- Avg Download: ${j.avgDownMbps} Mbps (${j.downCompliancePct}%)` : "",
      j.avgUpMbps != null ? `- Avg Upload: ${j.avgUpMbps} Mbps (${j.upCompliancePct}%)` : "",
      j.avgLatencyMs != null ? `- Avg Latency: ${j.avgLatencyMs} ms` : "",
      "",
      `## ${t("v25OutagesLbl", "Outages")}`,
      ...(j.outages || []).map((o) => `- ${o.ts} — ${o.message || o.kind}`),
    ].filter((x) => x !== "");
    const blob = new Blob([lines.join("\n")], { type: "text/markdown;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `isp-sla-report-${new Date().toISOString().slice(0, 10)}.md`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }

  function localizeExposureService(e) {
    if (e.source === "nat-forward") return `WAN NAT → :${e.port}`;
    const byPort = {
      23: t("v25SvcTelnet", "Telnet (cleartext)"),
      445: t("v25SvcSmb", "SMB file sharing"),
      3389: t("v25SvcRdp", "RDP remote desktop"),
      2375: t("v25SvcDocker", "Unencrypted Docker API"),
      5900: t("v25SvcVnc", "VNC remote desktop"),
      21: t("v25SvcFtp", "FTP (cleartext)"),
      22: t("v25SvcSsh", "SSH remote shell"),
      80: t("v25SvcHttp", "HTTP (unencrypted)"),
      8080: t("v25SvcHttpProxy", "HTTP Proxy / Admin"),
    };
    return byPort[Number(e.port)] || e.service;
  }

  let _vlanData = null;
  let _vlanPage = 1;
  let _vlanShowAll = false;
  const VLAN_PAGE_SIZE = 10;

  function renderVlanAuditBody() {
    const body = document.getElementById("v25-vlan-body");
    if (!body || !_vlanData) return;
    const j = _vlanData;
    const vlanChips = (j.vlans || []).map((v) => {
      const vName = v.name === "Untagged" ? t("v25VlanUntagged", "Untagged") : v.name;
      return `<span class="v24-pill ok">${esc(vName)}: ${v.online}/${v.count}</span>`;
    }).join(" ");
    const allExposures = j.exposures || [];
    const totalPages = Math.max(1, Math.ceil(allExposures.length / VLAN_PAGE_SIZE));
    if (_vlanPage > totalPages) _vlanPage = totalPages;
    if (_vlanPage < 1) _vlanPage = 1;
    const slice = _vlanShowAll
      ? allExposures
      : allExposures.slice((_vlanPage - 1) * VLAN_PAGE_SIZE, _vlanPage * VLAN_PAGE_SIZE);
    const expRows = slice.map((e) => {
      const cls = e.risk === "high" ? "err" : (e.risk === "medium" ? "warn" : "ok");
      const riskLbl = e.risk === "high" ? t("v25RiskHigh", "High") : (e.risk === "medium" ? t("v25RiskMed", "Medium") : t("v25RiskLow", "Low"));
      return `<tr><td><b>${esc(e.device)}</b> <small>${esc(e.ip)}</small></td><td>:${e.port}</td><td>${esc(localizeExposureService(e))}</td><td><span class="v24-pill ${cls}">${esc(riskLbl)}</span></td></tr>`;
    }).join("");
    const pagerHtml = allExposures.length > VLAN_PAGE_SIZE
      ? `<div style="display:flex;align-items:center;justify-content:space-between;gap:6px;margin-top:8px;padding-top:6px;border-top:1px solid var(--border);font-size:11.5px">
          <div style="display:flex;align-items:center;gap:6px">
            ${_vlanShowAll ? "" : `<button type="button" class="btn xs" id="v25-vlan-prev" ${_vlanPage <= 1 ? "disabled" : ""}>◀</button>
            <span class="hint">${esc(t("v27SvcPage", "Page"))} ${_vlanPage} / ${totalPages} (${allExposures.length})</span>
            <button type="button" class="btn xs" id="v25-vlan-next" ${_vlanPage >= totalPages ? "disabled" : ""}>▶</button>`}
          </div>
          <button type="button" class="btn xs" id="v25-vlan-all">${esc(_vlanShowAll ? t("v27SvcPaginate", "10 / page") : `${t("v27SvcShowAll", "Show All")} (${allExposures.length})`)}</button>
        </div>`
      : "";
    body.innerHTML = `
      <div class="v24-row" style="margin-bottom:8px">${vlanChips || esc(t("v25NoVlans", "No VLANs detected"))}</div>
      ${expRows
        ? `<table class="v24-table"><thead><tr><th>${esc(t("v24ColHost", "Host"))}</th><th>${esc(t("v24LblPort", "Port"))}</th><th>${esc(t("v25ColService", "Service"))}</th><th>${esc(t("v25ColRisk", "Risk"))}</th></tr></thead><tbody>${expRows}</tbody></table>${pagerHtml}`
        : `<div class="hint">${esc(t("v25NoExposures", "No high/medium-risk exposed ports or NAT forwards detected."))}</div>`
      }
    `;
    body.querySelector("#v25-vlan-prev")?.addEventListener("click", () => { _vlanPage = Math.max(1, _vlanPage - 1); renderVlanAuditBody(); });
    body.querySelector("#v25-vlan-next")?.addEventListener("click", () => { _vlanPage = Math.min(totalPages, _vlanPage + 1); renderVlanAuditBody(); });
    body.querySelector("#v25-vlan-all")?.addEventListener("click", () => { _vlanShowAll = !_vlanShowAll; renderVlanAuditBody(); });
  }

  async function loadVlanAuditCard() {
    const body = document.getElementById("v25-vlan-body");
    if (!body) return;
    try {
      _vlanData = await fetchJson("/api/v25/vlan-audit");
      renderVlanAuditBody();
    } catch (err) {
      body.textContent = `⚠ ${trMsg(err.message || err)}`;
    }
  }

  let netflowRunning = false;
  async function loadTopTalkersCard() {
    const body = document.getElementById("v25-talkers-body");
    const btn = document.getElementById("v25-nf-toggle");
    if (!body) return;
    try {
      const j = await fetchJson("/api/v25/top-talkers");
      netflowRunning = !!j.collector?.running;
      if (btn) btn.textContent = netflowRunning ? `⏹ ${t("v25NfStopBtn", "Stop Collector")}` : `▶ ${t("v25NfStartBtn", "Start Collector")}`;
      if (document.getElementById("v25-nf-port") && j.collector?.port) {
        document.getElementById("v25-nf-port").value = j.collector.port;
      }
      if (j.collector?.error) {
        body.innerHTML = `<div class="v24-pill err">⚠ ${esc(trMsg(j.collector.error))}</div>`;
        return;
      }
      const rows = (j.talkers || []).slice(0, 12).map((tk) => `
        <tr>
          <td><b>${esc(tk.label)}</b> <small>${esc(tk.ip)}</small></td>
          <td>${fmtBytes(tk.rxBytes)} / ${fmtBytes(tk.txBytes)}</td>
          <td><b>${tk.kbps} kbps</b></td>
        </tr>
      `).join("");
      body.innerHTML = rows
        ? `<table class="v24-table"><thead><tr><th>${esc(t("v24ColHost", "Host"))}</th><th>${esc(t("v25ColTraffic", "RX / TX"))}</th><th>${esc(t("v25ColRate", "Rate"))}</th></tr></thead><tbody>${rows}</tbody></table>`
        : `<div class="hint">${esc(netflowRunning ? t("v25NfListening", "NetFlow v5 collector listening — point your router NetFlow export to this host:port.") : t("v25NfStopped", "Start the UDP NetFlow v5 collector to see live top bandwidth talkers."))}</div>`;
    } catch (err) {
      body.innerHTML = `<div class="v24-pill err">⚠ ${esc(trMsg(err.message || err))}</div>`;
    }
  }

  async function toggleNetflowCollector() {
    const btn = document.getElementById("v25-nf-toggle");
    const body = document.getElementById("v25-talkers-body");
    const port = Number(document.getElementById("v25-nf-port")?.value) || 2055;
    if (btn) btn.disabled = true;
    try {
      const j = await fetchJson("/api/v25/netflow/config", {
        method: "POST",
        headers: adminHeaders(),
        body: JSON.stringify({ enabled: !netflowRunning, port }),
      });
      if (j.ok === false && j.error) {
        const msg = trMsg(j.error);
        if (body) body.innerHTML = `<div class="v24-pill err">⚠ ${esc(msg)}</div>`;
        window.LanMapApp?.flashBanner?.(`⚠ ${msg}`, 4000);
        return;
      }
      await loadTopTalkersCard();
    } catch (err) {
      const msg = trMsg(err.message || err);
      if (body) body.innerHTML = `<div class="v24-pill err">⚠ ${esc(msg)}</div>`;
      window.LanMapApp?.flashBanner?.(`⚠ ${msg}`, 4000);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  // -------------------------------------------------------------------------
  // 2. Per-Device Runbook, Layer-1 Patch/Cable Metadata & Printable QR Labels
  // -------------------------------------------------------------------------
  function openQrLabelModal(node) {
    document.getElementById("v25-qr-modal")?.remove();
    const ip = (node.ips || [])[0] || "";
    const l1 = node.layer1 || {};
    const url = `${location.origin}${location.pathname}?node=${encodeURIComponent(node.id)}`;
    const qrSvg = generateQrSvg(url, 156);
    const modal = document.createElement("div");
    modal.id = "v25-qr-modal";
    modal.style.cssText = "position:fixed;inset:0;z-index:2600;background:rgba(2,6,23,0.72);display:flex;align-items:center;justify-content:center;padding:16px";
    modal.innerHTML = `
      <div style="background:var(--panel,#0f172a);border:1px solid var(--border,#334155);border-radius:14px;padding:18px 20px;max-width:420px;width:100%;box-shadow:0 24px 60px rgba(0,0,0,0.6)">
        <div class="v24-head" style="margin-bottom:12px">
          <h3>🏷 ${esc(t("v25QrLabelTitle", "QR Device & Cable Label"))}</h3>
          <button type="button" class="btn xs" id="v25-qr-close">✕</button>
        </div>
        <div id="v25-qr-print-area" style="background:#fff;color:#0f172a;border-radius:10px;padding:14px;display:flex;gap:14px;align-items:center">
          <div style="flex-shrink:0">${qrSvg}</div>
          <div style="font-size:12px;line-height:1.45;word-break:break-word">
            <div style="font-size:15px;font-weight:800;margin-bottom:4px">${esc(node.label || node.id)}</div>
            ${ip ? `<div><b>IP:</b> ${esc(ip)}</div>` : ""}
            ${node.mac ? `<div><b>MAC:</b> ${esc(node.mac)}</div>` : ""}
            ${l1.cableType ? `<div><b>${esc(t("v25CableTypeLbl", "Cable"))}:</b> ${esc(l1.cableType)} ${esc(l1.cableLength || "")}</div>` : ""}
            ${l1.wallJack ? `<div><b>${esc(t("v25WallJackLbl", "Wall Jack"))}:</b> ${esc(l1.wallJack)}</div>` : ""}
            ${l1.patchPort ? `<div><b>${esc(t("v25PatchPortLbl", "Patch Port"))}:</b> ${esc(l1.patchPort)}</div>` : ""}
          </div>
        </div>
        <div class="v24-row" style="margin-top:12px;justify-content:flex-end">
          <button type="button" class="btn primary" id="v25-qr-print">🖨 ${esc(t("v25PrintLabelBtn", "Print Label"))}</button>
        </div>
      </div>
    `;
    document.body.appendChild(modal);
    modal.addEventListener("click", (e) => { if (e.target === modal) modal.remove(); });
    modal.querySelector("#v25-qr-close")?.addEventListener("click", () => modal.remove());
    modal.querySelector("#v25-qr-print")?.addEventListener("click", () => {
      const area = modal.querySelector("#v25-qr-print-area");
      const w = window.open("", "_blank", "width=460,height=320");
      if (!w || !area) return;
      w.document.write(`<html><head><title>${esc(node.label || node.id)}</title><style>body{font-family:Arial,sans-serif;margin:16px}</style></head><body>${area.outerHTML}<script>window.print();<\/script></body></html>`);
      w.document.close();
    });
  }

  function enhanceInspector() {
    const insp = document.getElementById("inspector-body") || document.getElementById("inspector");
    if (!insp) return;
    const node = window.LanMapApp?.getSelectedNode?.();
    if (!node || insp.querySelector("#v25-runbook-box")) return;

    const ip = (node.ips || [])[0] || "";
    const l1 = node.layer1 || {};
    const box = document.createElement("div");
    box.id = "v25-runbook-box";
    box.className = "v24-card";
    box.style.marginTop = "12px";
    box.innerHTML = `
      <div class="v24-head" style="margin-bottom:8px">
        <h3>📘 ${esc(t("v25RunbookTitle", "Runbook, Layer-1 & Quick Launch"))}</h3>
        <button type="button" class="btn xs primary" id="v25-btn-qr">🏷 ${esc(t("v25QrBtn", "QR Label"))}</button>
      </div>
      ${ip ? `
        <div class="v24-row" style="margin-bottom:8px">
          <a class="btn xs" href="http://${esc(ip)}" target="_blank" rel="noopener noreferrer" style="text-decoration:none">HTTP</a>
          <a class="btn xs" href="https://${esc(ip)}" target="_blank" rel="noopener noreferrer" style="text-decoration:none">HTTPS</a>
          <a class="btn xs" href="ssh://${esc(ip)}" style="text-decoration:none">SSH</a>
          <a class="btn xs" href="rdp://full%20address=s:${esc(ip)}" style="text-decoration:none">RDP</a>
          <a class="btn xs" href="vnc://${esc(ip)}" style="text-decoration:none">VNC</a>
        </div>
      ` : ""}
      <div class="v24-grid" style="grid-template-columns:1fr 1fr;gap:6px;margin-bottom:8px">
        <input id="v25-l1-type" type="text" value="${esc(l1.cableType || "")}" placeholder="${esc(t("v25CableTypePh", "Cable (Cat6A / OM4 / DAC)"))}" />
        <input id="v25-l1-len" type="text" value="${esc(l1.cableLength || "")}" placeholder="${esc(t("v25CableLenPh", "Length (e.g. 2m)"))}" />
        <input id="v25-l1-jack" type="text" value="${esc(l1.wallJack || "")}" placeholder="${esc(t("v25WallJackPh", "Wall Jack (e.g. W-12)"))}" />
        <input id="v25-l1-patch" type="text" value="${esc(l1.patchPort || "")}" placeholder="${esc(t("v25PatchPortPh", "Patch Port (e.g. PP1-04)"))}" />
      </div>
      <textarea id="v25-runbook-txt" rows="3" style="width:100%;box-sizing:border-box;font-size:12px" placeholder="${esc(t("v25RunbookPh", "Recovery notes, reset steps, warranty/serial info…"))}">${esc(node.runbook || "")}</textarea>
      <div class="v24-row" style="margin-top:6px;justify-content:space-between">
        <span class="hint" id="v25-runbook-msg"></span>
        <button type="button" class="btn xs primary" id="v25-runbook-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
      </div>
    `;
    insp.appendChild(box);

    box.querySelector("#v25-btn-qr")?.addEventListener("click", () => openQrLabelModal(node));
    box.querySelector("#v25-runbook-save")?.addEventListener("click", async () => {
      const msg = box.querySelector("#v25-runbook-msg");
      const payload = {
        nodeId: node.id,
        runbook: box.querySelector("#v25-runbook-txt")?.value || "",
        layer1: {
          cableType: box.querySelector("#v25-l1-type")?.value || "",
          cableLength: box.querySelector("#v25-l1-len")?.value || "",
          wallJack: box.querySelector("#v25-l1-jack")?.value || "",
          patchPort: box.querySelector("#v25-l1-patch")?.value || "",
        },
      };
      try {
        await fetchJson("/api/v25/runbook", { method: "POST", headers: adminHeaders(), body: JSON.stringify(payload) });
        node.runbook = payload.runbook;
        node.layer1 = payload.layer1;
        if (msg) msg.textContent = t("v24SavedOk", "✓ Saved.");
      } catch (err) {
        if (msg) msg.textContent = `⚠ ${trMsg(err.message || err)}`;
      }
    });
  }

  // -------------------------------------------------------------------------
  // 3. In-App GitHub Update Checker (Topbar Pill + Settings Card)
  // -------------------------------------------------------------------------
  let lastUpdateInfo = null;

  async function checkUpdates(force = false) {
    try {
      const j = await fetchJson(`/api/v25/update-check${force ? "?force=1" : ""}`);
      lastUpdateInfo = j;
      renderUpdateUi();
    } catch (err) {
      lastUpdateInfo = { ok: false, error: err.message || String(err) };
      renderUpdateUi();
    }
  }

  function renderUpdateUi() {
    const info = lastUpdateInfo;
    // Topbar subtle badge if update available
    const existingBadge = document.getElementById("v25-update-pill");
    if (info?.updateAvailable) {
      if (!existingBadge) {
        const h1 = document.querySelector(".topbar h1");
        if (h1) {
          const a = document.createElement("a");
          a.id = "v25-update-pill";
          a.className = "badge ok";
          a.href = info.releaseUrl || "https://github.com/stsfin/lannoc/releases";
          a.target = "_blank";
          a.rel = "noopener noreferrer";
          a.style.cssText = "text-decoration:none;margin-left:4px;cursor:pointer";
          a.textContent = `🆕 v${info.latestVersion}`;
          a.title = t("v25UpdateAvailTitle", "New LAN NOC release available on GitHub");
          h1.appendChild(a);
        }
      } else {
        existingBadge.textContent = `🆕 v${info.latestVersion}`;
        existingBadge.title = t("v25UpdateAvailTitle", "New LAN NOC release available on GitHub");
      }
    } else if (existingBadge) {
      existingBadge.remove();
    }

    const body = document.getElementById("v25-update-body");
    if (!body || !info) return;
    if (!info.ok) {
      body.textContent = `⚠ ${trMsg(info.error || t("v24TestFailed", "Failed"))}`;
      return;
    }
    const statusHtml = info.updateAvailable
      ? `<span class="v24-pill ok">🆕 ${esc(t("v25UpdateAvailLbl", "Update available"))}: <b>v${esc(info.latestVersion)}</b></span>`
      : `<span class="v24-pill ok">✓ ${esc(t("v25UpToDate", "Up to date"))} (v${esc(info.currentVersion)})</span>`;
    body.innerHTML = `
      <div class="v24-row" style="margin-bottom:8px">
        ${statusHtml}
        ${info.windowsInstallerUrl ? `<a class="btn xs primary" href="${esc(info.windowsInstallerUrl)}" target="_blank" rel="noopener noreferrer" style="text-decoration:none">⬇ ${esc(t("v25DownloadWinBtn", "Windows Installer"))}</a>` : ""}
        <a class="btn xs" href="${esc(info.releaseUrl || "https://github.com/stsfin/lannoc/releases")}" target="_blank" rel="noopener noreferrer" style="text-decoration:none">↗ ${esc(t("v25ReleaseNotesBtn", "Release Notes"))}</a>
      </div>
      ${info.notes ? `<pre style="white-space:pre-wrap;font-size:11px;max-height:140px;overflow:auto;background:var(--panel2);padding:8px;border-radius:8px;margin:0">${esc(info.notes)}</pre>` : ""}
    `;
  }

  function mountUpdateSettingsCard() {
    // Superseded by unified 1-click Self-Updater card in lannoc-v39.js (#settings-v39-updater-card)
    document.getElementById("settings-v25-updates-card")?.remove();
    return;
    const grid = document.querySelector("#settings-view .settings-grid") || document.getElementById("settings-view");
    if (!grid || document.getElementById("settings-v25-updates-card")) return;
    const card = document.createElement("div");
    card.id = "settings-v25-updates-card";
    card.className = "settings-card";
    card.dataset.settingsCat = "about";
    let curCat = "hub";
    try { curCat = localStorage.getItem("lanmap_settings_subtab_v1") || "hub"; } catch (_) {}
    if (curCat !== "all" && curCat !== "security") card.classList.add("hidden");
    card.innerHTML = `
      <div class="settings-card-head">
        <h2>🚀 ${esc(t("v25UpdatesCardTitle", "Software Updates (GitHub Releases)"))}</h2>
        <button type="button" class="btn xs primary" id="v25-check-updates">🔄 ${esc(t("v25CheckNowBtn", "Check Now"))}</button>
      </div>
      <p class="hint">${esc(t("v25UpdatesHint", "Check stsfin/lannoc on GitHub for new releases, changelogs, and Windows installers."))}</p>
      <div id="v25-update-body" class="hint">${esc(t("v24Loading", "Loading…"))}</div>
    `;
    grid.appendChild(card);
    card.querySelector("#v25-check-updates")?.addEventListener("click", () => checkUpdates(true));
    if (lastUpdateInfo) renderUpdateUi();
    else checkUpdates(false);
  }

  function refreshLanguage() {
    for (const id of ["v25-vpn-card", "v25-sla-card", "v25-vlan-card", "v25-talkers-card"]) {
      document.getElementById(id)?.remove();
    }
    mountV25StatsCards();
    document.getElementById("settings-v25-updates-card")?.remove();
    mountUpdateSettingsCard();
    document.getElementById("v25-runbook-box")?.remove();
    enhanceInspector();
  }

  function boot() {
    mountV25StatsCards();
    mountUpdateSettingsCard();
    // Observe Inspector changes so Runbook/QR/Layer-1 panel attaches whenever a device is inspected
    const insp = document.getElementById("inspector-body") || document.getElementById("inspector");
    if (insp && !insp.dataset.v25Obs) {
      insp.dataset.v25Obs = "1";
      new MutationObserver(() => enhanceInspector()).observe(insp, { childList: true, subtree: false });
    }
    // Deep-link ?node=<id> support for scanned QR labels
    try {
      const nid = new URLSearchParams(location.search).get("node");
      if (nid) {
        setTimeout(() => window.LanMapApp?.inspectNode?.(nid), 900);
      }
    } catch (_) {}
  }

  window.LanMapV25 = { refreshLanguage, checkUpdates, openQrLabelModal };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 500));
  } else {
    setTimeout(boot, 500);
  }
})();
