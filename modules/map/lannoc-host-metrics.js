/* Z9 Control Center — Load, memory and disks of servers and printers: the button, the box in the side panel, and restart and shutdown. */
(() => {
  "use strict";

  const { fmtBytes, t, trMsg, esc, postJson, errorFrom, serverText, sendUnlessLocked, errorText, settings, fmtNum } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);

  let metricsBusy = false;

  function extractHostname(rawHost) {
    const cleaned = String(rawHost || "").trim();
    if (!cleaned) return "";
    try {
      const withScheme = /^https?:\/\//i.test(cleaned) ? cleaned : `http://${cleaned}`;
      return new URL(withScheme).hostname.toLowerCase();
    } catch {
      return cleaned.replace(/^https?:\/\//i, "").split("/")[0].split(":")[0].toLowerCase();
    }
  }

  function isMetricsEligibleNode(node) {
    if (!node) return false;
    const ports = new Set((node.ports || []).map(Number));
    if (ports.has(9100)) return true;
    if (window.LanMapPrusa?.isPrinter?.(node)) return false;  // it has its own box, with live values
    if (node.metrics && typeof node.metrics === "object") return true;

    const ips = new Set((node.ips || []).map(x => String(x).trim().toLowerCase()));
    const prusaHost = extractHostname(settings()?.integrations?.prusaHost);
    const truenasHost = extractHostname(settings()?.integrations?.truenasHost);
    const winHosts = String(settings()?.integrations?.windowsHost || "").toLowerCase().split(/[,;\s]+/).filter(Boolean);
    if (ports.has(9182) || winHosts.some((h) => ips.has(h))) return true;
    if (prusaHost && ips.has(prusaHost)) return true;
    if (truenasHost && ips.has(truenasHost)) return true;
    return /truenas/i.test(`${node.label || ""} ${node.vendor || ""}`);
  }

  function applyTopologyMetrics(srvTopo) {
    if (!srvTopo || !Array.isArray(srvTopo.nodes)) return;
    const curNodes = window.LanMapApp?.getData?.()?.nodes || [];
    const freshById = new Map(srvTopo.nodes.map(n => [n.id, n]));
    for (const n of curNodes) {
      const fresh = freshById.get(n.id);
      if (fresh && fresh.metrics && typeof fresh.metrics === "object") {
        n.metrics = fresh.metrics;
      }
    }
  }

  async function fetchNodeMetrics(nodeId, triggerBtn) {
    if (metricsBusy) return;
    metricsBusy = true;
    const toolbarBtn = byId("btn-node-metrics");
    const btns = [toolbarBtn, triggerBtn].filter(Boolean);
    const prevTexts = btns.map(b => b.textContent);
    btns.forEach(b => {
      b.disabled = true;
      b.textContent = t("ui.metricsFetching", "⏳ Fetching…");
    });
    try {
      const body = nodeId ? { nodeId } : {};
      const resp = await fetch("/api/node-metrics", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body)
      });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok) throw errorFrom(res, resp.status);
      if (res.topology) {
        window.LanMapApp?.mergeServerSnapshot?.(res.topology, { version: res.topology.meta?.version });
        applyTopologyMetrics(res.topology);
      }
      window.LanMapApp?.saveData?.(false);
      window.LanMapApp?.render?.();
      window.LanMapApp?.renderInspector?.();
      const dur = ((Number(res.durationMs) || 0) / 1000).toFixed(1);
      const silent = Array.isArray(res.silent) ? res.silent : [];
      const who = silent.slice(0, 4).map((x) => `${x.name} (${errorText(x)})`).join("; ") + (silent.length > 4 ? ` +${silent.length - 4}` : "");
      window.LanMapApp?.flashBanner?.(`${t("ui.metricsUpdated", "📈 Updated metrics for")} ${Number(res.updated) || 0} ${t("ui.hostsInWord", "host(s) in")} ${dur}s`
        + (silent.length ? ` · ⚠ ${serverText("noAnswerFrom", "No answer from: {list}", { list: who })}` : ""), silent.length ? 9000 : 4500);
    } catch (err) {
      window.LanMapApp?.flashBanner?.(`${t("ui.metricsFailed", "⚠ Host metrics failed:")} ${trMsg(err.message)}`, 5500);
    } finally {
      metricsBusy = false;
      btns.forEach((b, idx) => {
        if (b && b.isConnected) {
          b.disabled = false;
          b.textContent = prevTexts[idx];
        }
      });
    }
  }

  function renderMetricsBoxHtml(node) {
    if (!isMetricsEligibleNode(node)) return "";
    const m = node.metrics && typeof node.metrics === "object" ? node.metrics : null;

    let bodyHtml = "";
    if (!m) {
      bodyHtml = `<div class="hint" style="font-size:11px">${t("ui.noHostMetricsYet", "No host metrics fetched yet. Click <b>Fetch Metrics</b> to query live data.")}</div>`;
    } else {
      const rows = [];
      if (m.cpuPct !== null && m.cpuPct !== undefined) {
        rows.push(`<div class="kv-row"><span>CPU</span><span>${esc(fmtNum(m.cpuPct, 0))}%</span></div>`);
      }
      if (m.cpuLoad1 !== null && m.cpuLoad1 !== undefined) {
        rows.push(`<div class="kv-row"><span>${esc(t("ui.cpuLoad1m", "CPU Load (1m)"))}</span><span>${esc(fmtNum(m.cpuLoad1, 2))}</span></div>`);
      }
      if (m.memPct !== null && m.memPct !== undefined) {
        rows.push(`<div class="kv-row"><span>${esc(t("ui.memoryUsed", "Memory Used"))}</span><span>${esc(fmtNum(m.memPct, 1))}%</span></div>`);
      }
      if (m.diskPct !== null && m.diskPct !== undefined && !(Array.isArray(m.disks) && m.disks.length)) {
        rows.push(`<div class="kv-row"><span>${esc(t("ui.rootDisk", "Root Disk (/)"))}</span><span>${esc(fmtNum(m.diskPct, 1))}%</span></div>`);
      }
      if (m.tempC !== null && m.tempC !== undefined) {
        rows.push(`<div class="kv-row"><span>${esc(t("ui.temperatureWord", "Temperature"))}</span><span>${esc(fmtNum(m.tempC, 1))} °C</span></div>`);
      }
      if (m.printerState) {
        rows.push(`<div class="kv-row"><span>${esc(t("ui.printerStateLbl", "Printer State"))}</span><span style="color:var(--accent);font-weight:600">${esc(m.printerState)}</span></div>`);
      }
      if (m.jobProgress !== null && m.jobProgress !== undefined) {
        rows.push(`<div class="kv-row"><span>${esc(t("ui.printProgressLbl", "Print Progress"))}</span><span>${esc(fmtNum(m.jobProgress, 1))}%</span></div>`);
      }
      if (m.nozzleTemp != null || m.bedTemp != null) {
        const noz = m.nozzleTemp != null ? `${fmtNum(m.nozzleTemp, 1)}°C` : "—";
        const bed = m.bedTemp != null ? `${fmtNum(m.bedTemp, 1)}°C` : "—";
        rows.push(`<div class="kv-row"><span>${esc(t("ui.nozzleBedLbl", "Nozzle / Bed"))}</span><span>${esc(noz)} / ${esc(bed)}</span></div>`);
      }
      if (Array.isArray(m.pools) && m.pools.length) {
        const fmtBytes = (b) => {
          const n = Number(b);
          if (!Number.isFinite(n) || n < 0) return "";
          const tb = 1024 ** 4;
          const gb = 1024 ** 3;
          return n >= tb ? `${(n / tb).toFixed(2)} TB` : `${(n / gb).toFixed(1)} GB`;
        };
        const freeLower = t("ui.freeLower", "free");
        const errLower = t("ui.errShort", "err");
        const poolWord = t("ui.poolWord", "Pool");
        for (const pool of m.pools) {
          const ok = pool.healthy !== false && String(pool.status || "").toUpperCase() === "ONLINE";
          const szStr = fmtBytes(pool.sizeBytes);
          const freeStr = fmtBytes(pool.freeBytes);
          const capNote = (freeStr && szStr) ? `${freeStr} ${freeLower} / ${szStr} · ` : (szStr ? `${szStr} · ` : "");
          const errNote = Number(pool.scanErrors) > 0 ? ` (${pool.scanErrors} ${errLower})` : "";
          rows.push(`<div class="kv-row"><span>${esc(poolWord)} ${esc(pool.name || "?")}</span><span style="color:${ok ? "var(--green)" : "var(--amber)"};font-weight:600">${esc(capNote)}${esc(pool.status || (ok ? t("ui.onlineUpper", "ONLINE") : t("ui.degradedUpper", "DEGRADED")))}${esc(errNote)}</span></div>`);
        }
      }
      if (m.diskCount != null) {
        rows.push(`<div class="kv-row"><span>${esc(t("ui.physicalDisksLbl", "Physical Disks"))}</span><span>${esc(m.diskCount)}</span></div>`);
      }
      if (Array.isArray(m.disks) && m.disks.length) {
        const driveWord = t("ui.driveWord", "Drive");
        const gbFree = t("ui.gbFreeSlash", "GB free /");
        for (const d of m.disks) {
          rows.push(`<div class="kv-row"><span>${esc(driveWord)} ${esc(d.drive || "?")}</span><span>${esc(d.freeGb)} ${esc(gbFree)} ${esc(d.sizeGb)} GB (${esc(d.usedPct)}%)</span></div>`);
        }
      }
      if (Array.isArray(m.services) && m.services.length) {
        const svcPills = m.services.map(s => {
          const run = String(s.state || "").toLowerCase() === "running";
          return `<span class="mac-pill ${run ? "ok" : "warn"}">${esc(s.name)}: ${esc(s.state)}</span>`;
        }).join(" ");
        rows.push(`<div style="display:flex;flex-wrap:wrap;gap:4px;margin-top:4px">${svcPills}</div>`);
      }
      if (m.error) {
        rows.push(`<div class="hint" style="color:var(--amber);font-size:11px">${esc(t("ui.notePrefix", "Note:"))} ${esc(trMsg(m.error))}</div>`);
      }
      if (m.updatedAt) {
        const tsStr = window.LanMapApp?.formatScanTime ? window.LanMapApp.formatScanTime(m.updatedAt) : m.updatedAt;
        rows.push(`<div class="kv-row"><span>${esc(t("ui.updatedWord", "Updated"))}</span><span>${esc(tsStr)}</span></div>`);
      }
      bodyHtml = rows.join("") || `<div class="hint" style="font-size:11px">${esc(t("ui.metricsNoReadings", "Metrics object present (no readings reported)."))}</div>`;
    }

    const powerHtml = (m && (m.osKind === "windows" || m.osKind === "truenas") && !window.LanMapViewLock.isReadOnly()) ? `
      <div style="display:flex;gap:6px;margin-top:6px">
        <button type="button" class="btn xs" id="btn-power-reboot" data-pkind="${esc(m.osKind)}" style="flex:1">${esc(t("ui.rebootBtn", "🔄 Reboot"))}</button>
        <button type="button" class="btn xs danger" id="btn-power-shutdown" data-pkind="${esc(m.osKind)}" style="flex:1">${esc(t("ui.shutdownBtn", "⏻ Shutdown"))}</button>
      </div>` : "";

    return `
      <div class="kv-box">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px">
          <span style="font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:0.4px">${esc(t("ui.hostMetricsTitle", "📊 Host Metrics"))}</span>
          <button type="button" class="btn xs" id="btn-insp-metrics">${esc(t("ui.fetchMetricsBtn", "📊 Fetch Metrics"))}</button>
        </div>
        ${bodyHtml}
        ${powerHtml}
      </div>
    `;
  }

  window.LanMapDevicePanel.add("tools", 70, {
    html: renderMetricsBoxHtml,
    bind(q, node) {
      const btn = q("btn-insp-metrics");
      btn?.addEventListener("click", () => fetchNodeMetrics(node.id, btn));
      const runPower = async (action, btnEl) => {
        const pkind = btnEl?.dataset?.pkind;
        const ip = window.LanMapDiagnostics.ip(q, node);
        if (!pkind || !ip) return;
        const actLabel = action === "reboot" ? t("ui.rebootVerb", "REBOOT") : t("ui.shutdownVerb", "SHUTDOWN");
        if (!(await window.LanMapUI.confirm(`${actLabel} ${node.label || ip} (${ip})?`, { danger: true, confirmText: actLabel }))) return;
        if (btnEl) btnEl.disabled = true;
        try {
          const res = await sendUnlessLocked((extra) => postJson("/api/power-action", { kind: pkind, host: ip, nodeId: node.id, action, ...extra }));
          if (!res) return;
          if (!res.ok) throw errorFrom(res, 200);
          window.LanMapApp?.flashBanner?.(`⚡ ${t("ui.powerCmdSent", "Power command sent")}`, 4000);
        } catch (err) {
          const trErr = trMsg(err.message);
          window.LanMapApp?.flashBanner?.(`${t("ui.powerActionFailed", "⚠ Power action failed:")} ${trErr}`, 5000);
        } finally {
          if (btnEl && btnEl.isConnected) btnEl.disabled = false;
        }
      };
      q("btn-power-reboot")?.addEventListener("click", (e) => runPower("reboot", e.currentTarget));
      q("btn-power-shutdown")?.addEventListener("click", (e) => runPower("shutdown", e.currentTarget));
    },
  });

  byId("btn-node-metrics")?.addEventListener("click", (e) => fetchNodeMetrics(null, e.currentTarget));
})();
