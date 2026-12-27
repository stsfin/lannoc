/* Z9 Control Center — Ping, port scan, DNS, traceroute, certificate and speed test of a device, in its side panel. */
(() => {
  "use strict";

  const { t, trMsg, esc, errorFrom, serverText, fmtNum, fmtMs } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);

  const WELL_KNOWN_PORTS = {
    21: "FTP",
    22: "SSH",
    23: "Telnet",
    25: "SMTP",
    53: "DNS",
    80: "HTTP",
    111: "RPC",
    139: "NetBIOS",
    443: "HTTPS",
    445: "SMB",
    515: "LPD",
    548: "AFP",
    631: "IPP",
    1883: "MQTT",
    3000: "Web",
    3389: "RDP",
    5000: "HTTP",
    8000: "HTTP",
    8008: "Cast",
    8080: "HTTP-Alt",
    8123: "Home Assistant",
    8443: "HTTPS-Alt",
    9000: "Web",
    9090: "Metrics/Web",
    9100: "Node Exporter",
    32400: "Plex"
  };

  const diagCache = new Map(); // nodeId -> { html, mode, ip }

  function formatDiagOutputHtml(mode, res) {
    if (mode === "ping") {
      const lossCol = Number(res.lossPct) > 0 ? "var(--red)" : "var(--green)";
      const rtts = Array.isArray(res.rtts) ? res.rtts.map(Number).filter(Number.isFinite) : [];
      const rttsStr = rtts.length ? rtts.map(r => `${fmtMs(r)}ms`).join(", ") : "—";
      let sparkHtml = "";
      if (rtts.length >= 2) {
        const w = 220, h = 34, pad = 4;
        const mn = Math.min(...rtts), mx = Math.max(...rtts);
        const span = Math.max(0.5, mx - mn);
        const pts = rtts.map((v, i) => {
          const x = pad + (i / Math.max(1, rtts.length - 1)) * (w - pad * 2);
          const y = h - pad - ((v - mn) / span) * (h - pad * 2);
          return [x.toFixed(1), y.toFixed(1)];
        });
        const poly = pts.map(p => p.join(",")).join(" ");
        const dots = pts.map((p, i) => `<circle cx="${p[0]}" cy="${p[1]}" r="2.5" fill="#38bdf8"><title>#${i + 1}: ${fmtMs(rtts[i])} ms</title></circle>`).join("");
        sparkHtml = `<svg viewBox="0 0 ${w} ${h}" style="width:100%;max-width:240px;height:36px;display:block;margin:6px 0 2px;background:var(--panel2);border-radius:6px;border:1px solid rgba(148,163,184,0.16)"><polyline fill="none" stroke="#38bdf8" stroke-width="1.8" stroke-linejoin="round" points="${poly}" />${dots}</svg>`;
      }
      const okLoss = t("ui.diagOkLoss", "{rx}/{tx} ok ({loss}% loss)").replace("{rx}", String(res.received ?? 0)).replace("{tx}", String(res.sent ?? 5)).replace("{loss}", String(fmtNum(res.lossPct, 0)));
      return `<div style="display:flex;justify-content:space-between;gap:8px;font-weight:600"><span>${esc(t("ui.pingWord", "Ping"))} ${esc(res.ip)}</span><span style="color:${lossCol}">${esc(okLoss)}</span></div>${sparkHtml}<div class="hint" style="font-family:ui-monospace,Consolas,monospace;font-size:11px;margin-top:3px">min ${esc(fmtMs(res.minMs))} · avg ${esc(fmtMs(res.avgMs))} · max ${esc(fmtMs(res.maxMs))} · jitter ${esc(fmtMs(res.jitterMs))} ms</div><div class="hint" style="font-size:10.5px;margin-top:2px">RTTs: ${esc(rttsStr)}</div>`;
    }
    if (mode === "ssl") {
      if (!res.found) {
        return `<div style="font-weight:600">🔐 ${esc(t("ui.v27SslTitle", "SSL / TLS Certificate"))} (${esc(res.ip)})</div><div class="hint" style="margin-top:4px">${esc(t("ui.v27SslNotFound", "No HTTPS/TLS certificate found on standard ports."))}</div>`;
      }
      const dl = typeof res.daysLeft === "number" ? res.daysLeft : null;
      const dlColor = dl === null ? "var(--muted)" : dl <= 7 ? "var(--red)" : dl <= 30 ? "var(--amber)" : "var(--green)";
      const dlTxt = dl === null ? "—" : dl < 0 ? `${t("ui.v27SslExpired", "Expired")} (${serverText("v83DaysShort", "{n} d", { n: Math.abs(dl) })})` : `${dl} ${t("ui.v27SslDaysLeft", "days left")}`;
      const sans = Array.isArray(res.sans) && res.sans.length ? `<div class="hint" style="font-size:10.5px;margin-top:4px;word-break:break-all">SANs: ${esc(res.sans.join(", "))}</div>` : "";
      return `
        <div style="display:flex;justify-content:space-between;gap:8px;font-weight:600;align-items:center">
          <span>🔐 :${esc(res.port)} (${esc(res.tlsVersion || "TLS")})</span>
          <span style="color:${dlColor}">${esc(dlTxt)}</span>
        </div>
        <div class="kv-row" style="font-size:11px;margin-top:4px"><span>${esc(t("ui.v27SslSubject", "Subject"))}</span><span style="text-align:right;word-break:break-all">${esc(res.subject || "—")}</span></div>
        <div class="kv-row" style="font-size:11px"><span>${esc(t("ui.v27SslIssuer", "Issuer"))}</span><span style="text-align:right;word-break:break-all">${esc(res.issuer || "—")}${res.selfSigned ? ` <span class="mac-pill warn">${esc(t("ui.v27SslSelfSigned", "Self-Signed"))}</span>` : ""}</span></div>
        <div class="kv-row" style="font-size:11px"><span>${esc(t("ui.v27SslExpires", "Expires"))}</span><span>${esc(res.notAfter || "—")}</span></div>
        ${sans}
      `;
    }
    if (mode === "ports") {
      const open = Array.isArray(res.openPorts) ? res.openPorts : [];
      const dur = fmtMs(res.durationMs);
      const chips = open.length
        ? open.map(p => {
            const name = WELL_KNOWN_PORTS[Number(p)];
            return `<span class="mac-pill ok">${Number(p)}${name ? " · " + esc(name) : ""}</span>`;
          }).join(" ")
        : `<span class="hint">${esc(t("ui.noOpenPorts", "No open ports detected in common scan list."))}</span>`;
      return `<div style="display:flex;justify-content:space-between;gap:8px;font-weight:600"><span>${esc(t("ui.openPortsCount", "Open Ports ({n})").replace("{n}", String(open.length)))}</span><span class="hint">${esc(res.scannedCount || 26)} ${esc(t("ui.scannedWord", "scanned"))} · ${esc(dur)} ms</span></div><div style="display:flex;flex-wrap:wrap;gap:4px;margin-top:5px">${chips}</div>`;
    }
    if (mode === "traceroute") {
      const hops = Array.isArray(res.hops) ? res.hops : [];
      if (!hops.length) {
        return `<div style="font-weight:600">${esc(t("ui.tracerouteWord", "Traceroute"))} (${esc(res.ip)})</div><div class="hint" style="margin-top:3px">${esc(t("ui.noHopsReturned", "No hops returned (target may block ICMP/UDP or traceroute unavailable)."))}</div>`;
      }
      const rows = hops.map(h => {
        const rttVal = h.rttMs !== undefined ? h.rttMs : h.avgMs;
        const msStr = rttVal !== null && rttVal !== undefined ? `${fmtMs(rttVal)} ms` : "*";
        return `<div class="kv-row" style="font-family:ui-monospace,Consolas,monospace;font-size:11px"><span>#${esc(h.hop)} · ${esc(h.ip || "*")}</span><span>${esc(msStr)}</span></div>`;
      }).join("");
      return `<div style="display:flex;justify-content:space-between;gap:8px;font-weight:600"><span>${esc(t("ui.tracerouteWord", "Traceroute"))} (${esc(res.ip)})</span><span class="hint">${hops.length} ${esc(t("ui.hopsWord", "hop(s)"))}</span></div><div style="margin-top:4px">${rows}</div>`;
    }
    if (mode === "speedtest") {
      const mbps = Number(res.mbps) || 0;
      const kb = Math.round((Number(res.bytesRead) || 0) / 1024);
      const how = res.tool === "iperf3" ? `iperf3 · ↓ ${fmtNum(res.downloadMbps, 0)} · ↑ ${fmtNum(res.uploadMbps, 0)} Mbps`
        : res.tool === "http" ? `HTTP :${res.testedPort} (${kb} KB / ${fmtMs(res.durationMs)} ms)`
        : res.testedPort ? serverText("diagSmallPage", "The web page on port {port} is too small to show the speed of the network. Start iperf3 -s on the device for a real result.", { port: res.testedPort })
        : t("ui.noOpenHttpSpeed", "No open HTTP endpoint for throughput sample");
      const iperfNote = res.iperf3Open
        ? `<span class="mac-pill ok" style="margin-top:4px;display:inline-block">${esc(t("ui.iperfOpen", "iperf3 :5201 OPEN"))}</span>`
        : `<span class="hint" style="font-size:10.5px">${esc(t("ui.iperfClosed", "iperf3 (:5201) closed"))}</span>`;
      return `<div style="display:flex;justify-content:space-between;gap:8px;font-weight:600"><span>${esc(t("ui.lanSpeedTest", "LAN Speed Test"))}</span><span style="color:${mbps > 0 ? "var(--green)" : "var(--muted)"}">${mbps > 0 ? esc(fmtNum(mbps, 2)) + " Mbps" : "—"}</span></div><div class="hint" style="font-size:10.5px;margin-top:3px">${esc(how)}</div><div style="margin-top:3px">${iperfNote}</div>`;
    }
    const hostname = res.hostname ? String(res.hostname) : "";
    const aliases = Array.isArray(res.aliases) ? res.aliases.filter(Boolean) : [];
    const aliasHtml = aliases.length ? `<div class="hint" style="font-size:10.5px;margin-top:2px">${esc(t("ui.aliasesLabel", "Aliases:"))} ${esc(aliases.join(", "))}</div>` : "";
    return `<div style="font-weight:600">${esc(t("ui.reverseDns", "Reverse DNS"))} (${esc(res.ip)})</div><div class="hint" style="font-family:ui-monospace,Consolas,monospace;font-size:11.5px;margin-top:2px;color:${hostname ? "var(--text)" : "var(--muted)"}">${hostname ? esc(hostname) : esc(t("ui.noPtrFound", "No PTR hostname record found"))}</div>${aliasHtml}`;
  }

  async function runDeviceDiagnostic(node, mode, ip, triggerBtn) {
    if (!node || !ip) return;
    const id = node.id;
    let outEl = byId("diag-output");
    // The panel may have been drawn again meanwhile, also for another device
    const outNow = () => (window.LanMapApp?.getSelected?.()?.id === id ? byId("diag-output") : null);
    const btnPing = byId("btn-diag-ping");
    const btnPorts = byId("btn-diag-ports");
    const btnDns = byId("btn-diag-dns");
    const btnTrace = byId("btn-diag-trace");
    const btnSpeed = byId("btn-diag-speed");
    const allBtns = [btnPing, btnPorts, btnDns, btnTrace, byId("btn-diag-ssl"), btnSpeed].filter(Boolean);
    const prevText = triggerBtn ? triggerBtn.textContent : "";

    allBtns.forEach(b => { b.disabled = true; });
    if (triggerBtn) triggerBtn.textContent = t("ui.runningBtn", "⏳ Running…");
    if (outEl) {
      outEl.classList.remove("hidden");
      outEl.innerHTML = `<div class="hint">${esc(t("ui.diagRunningOn", "Running {mode} on {ip}…").replace("{mode}", () => prevText || mode).replace("{ip}", ip))}</div>`;
    }

    let reRendered = false;
    try {
      const savePorts = mode === "ports" && !window.LanMapViewLock.isReadOnly();
      const resp = await fetch("/api/diagnostics", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ip, mode, nodeId: node.id, savePorts })
      });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok) throw errorFrom(res, resp.status);

      const html = formatDiagOutputHtml(mode, res);
      diagCache.set(node.id, { html, mode, ip });
      outEl = outNow();
      if (outEl) {
        outEl.classList.remove("hidden");
        outEl.innerHTML = html;
      }

      if (mode === "ports" && Array.isArray(res.openPorts) && !window.LanMapViewLock.isReadOnly()) {
        const node = window.LanMapApp.getNode(id);
        if (!node) return;
        node.ports = [...new Set([...(node.ports || []).map(Number), ...res.openPorts])].sort((x, y) => x - y); // one added by hand stays
        if (res.topology) {
          window.LanMapApp?.mergeServerSnapshot?.(res.topology, { version: res.topology.meta?.version });
          const fresh = (res.topology.nodes || []).find(n => n.id === node.id);
          if (fresh && Array.isArray(fresh.ports)) node.ports = fresh.ports;
        }
        window.LanMapApp?.saveData?.(false);
        reRendered = true;
        window.LanMapApp?.render?.();
        window.LanMapApp?.renderInspector?.();
      }
    } catch (err) {
      const trErr = trMsg(err.message);
      const errHtml = `<div style="color:var(--danger-text)">${esc(t("ui.diagFailedPrefix", "Diagnostic failed:"))} ${esc(trErr)}</div>`;
      diagCache.set(node.id, { html: errHtml, mode, ip });
      outEl = outNow();
      if (outEl) {
        outEl.classList.remove("hidden");
        outEl.innerHTML = errHtml;
      }
    } finally {
      if (!reRendered) {
        allBtns.forEach(b => { if (b && b.isConnected) b.disabled = false; });
        if (triggerBtn && triggerBtn.isConnected) triggerBtn.textContent = prevText;
      }
    }
  }

  // The address that is chosen in the panel. The routes are for IPv4 only.
  const ipOf = (q, node) => q("diag-ip-select")?.value || (node.ips || []).find((ip) => ip && !String(ip).includes(":")) || "";

  window.LanMapDevicePanel.add("tools", 10, {
    html(node) {
      // the diagnostics routes are IPv4-only (validate_ipv4): offering an IPv6 address made every button fail
      const ips = Array.isArray(node.ips) ? node.ips.filter((ip) => ip && !String(ip).includes(":")) : [];
      const cachedDiag = diagCache.get(node.id);

      return ips.length ? `
        <div class="kv-box" data-panel="diagnostics">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap">
            <span style="font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:0.4px">${esc(t("ui.liveDiagnosticsTitle", "Live Diagnostics"))}</span>
            ${ips.length > 1
              ? `<select id="diag-ip-select" class="btn xs" style="max-width:140px">${ips.map(ip => `<option value="${esc(ip)}">${esc(ip)}</option>`).join("")}</select>`
              : `<span class="hint" style="font-family:ui-monospace,Consolas,monospace">${esc(ips[0])}</span>`}
          </div>
          <div style="display:flex;gap:5px;flex-wrap:wrap">
            <button type="button" class="btn xs" id="btn-diag-ping">${esc(t("ui.diagPingBtn", "📶 Ping 5x"))}</button>
            <button type="button" class="btn xs" id="btn-diag-ports">${esc(t("ui.diagPortsBtn", "🔎 Port Scan"))}</button>
            <button type="button" class="btn xs" id="btn-diag-dns">${esc(t("ui.diagDnsBtn", "🏷 DNS"))}</button>
            <button type="button" class="btn xs" id="btn-diag-trace">${esc(t("ui.diagTraceBtn", "🛣 Traceroute"))}</button>
            <button type="button" class="btn xs" id="btn-diag-ssl">${esc(t("ui.v27DiagSslBtn", "🔐 SSL Cert"))}</button>
            <button type="button" class="btn xs" id="btn-diag-speed">${esc(t("ui.diagSpeedBtn", "⚡ Speed Test"))}</button>
          </div>
          <div class="diag-output${cachedDiag ? "" : " hidden"}" id="diag-output">${cachedDiag ? cachedDiag.html : ""}</div>
        </div>
      ` : "";
    },
    bind(q, node) {
      const modes = { ping: "ping", ports: "ports", dns: "dns", trace: "traceroute", ssl: "ssl", speed: "speedtest" };
      for (const [id, mode] of Object.entries(modes)) {
        const btn = q(`btn-diag-${id}`);
        btn?.addEventListener("click", () => runDeviceDiagnostic(node, mode, ipOf(q, node), btn));
      }
    },
  });

  window.LanMapDiagnostics = { ip: ipOf };
})();
