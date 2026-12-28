/* Z9 Control Center — Checks the web pages and ports of the devices: the button, the box in the side panel and the latency card on Stats. */
(() => {
  "use strict";

  const { t, trMsg, esc, errorFrom, setHtml, daysShort, emptyHint } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);

  const PROBE_PORTS = new Set([8123, 32400, 80, 443, 8443, 9100, 22, 3389]);

  let serviceCheckBusy = false;
  let serviceHistory = {};
  let problem = "";

  function fmtRelTime(iso) {
    if (!iso) return "";
    const d = new Date(iso);
    if (isNaN(d.getTime())) return String(iso);
    const diffSec = Math.max(0, Math.round((Date.now() - d.getTime()) / 1000));
    if (diffSec < 10) return t("ui.relJustNow", "just now");
    if (diffSec < 60) return t("ui.relSecAgo", "{n}s ago").replace("{n}", String(diffSec));
    const diffMin = Math.round(diffSec / 60);
    if (diffMin < 60) return t("ui.relMinAgo", "{n}m ago").replace("{n}", String(diffMin));
    const diffHr = Math.round(diffMin / 60);
    if (diffHr < 24) return t("ui.relHrAgo", "{n}h ago").replace("{n}", String(diffHr));
    return t("ui.relDayAgo", "{n}d ago").replace("{n}", String(Math.round(diffHr / 24)));
  }

  async function runServiceCheck(triggerBtn, nodeId) {
    if (serviceCheckBusy) return;
    serviceCheckBusy = true;
    // From the side panel only that device is probed; the toolbar button probes the whole map.
    const toolbarBtn = nodeId ? null : byId("btn-service-check");
    const btns = [toolbarBtn, triggerBtn].filter(Boolean);
    const prevTexts = btns.map(b => b.textContent);
    btns.forEach(b => {
      b.disabled = true;
      b.textContent = t("ui.probingBtn", "⏳ Probing...");
    });
    window.LanMapApp?.flashBanner(t("ui.probingServices", "Probing homelab services (HTTP/TCP)..."), 12000);

    try {
      const resp = await fetch("/api/service-check", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(nodeId ? { nodeIds: [nodeId] } : {}),
      });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok || !res.topology) throw errorFrom(res, resp.status);

      window.LanMapApp?.mergeServerSnapshot(res.topology, { version: res.topology.meta?.version });
      // Ensure services array syncs even if mergeServerSnapshot doesn't copy empty arrays
      const dataNodes = window.LanMapApp?.getData()?.nodes || [];
      const freshById = new Map((res.topology.nodes || []).map(n => [n.id, n]));
      for (const n of dataNodes) {
        const f = freshById.get(n.id);
        if (f && Array.isArray(f.services)) n.services = f.services;
      }

      window.LanMapApp?.saveData(false);
      window.LanMapApp?.render();
      window.LanMapApp?.renderInspector();

      const secs = ((Number(res.durationMs) || 0) / 1000).toFixed(1);
      window.LanMapApp?.flashBanner(
        `${t("ui.probedWord", "🩺 Probed")} ${res.checked || 0} ${t("ui.servicesWord", "service(s) in")} ${secs}s: ${res.up || 0} ${t("ui.svcUpWord", "up")}, ${res.down || 0} ${t("ui.svcDownWord", "down")}`,
        6000
      );
      if (["stats", "audit"].includes(window.LanMapApp?.getActiveTab())) window.LanMapDeviceEvents.load();
    } catch (err) {
      window.LanMapApp?.flashBanner(`⚠ ${t("ui.probeFailed", "Service probe failed")}: ${trMsg(err.message)}`, 6000);
    } finally {
      serviceCheckBusy = false;
      btns.forEach((b, idx) => {
        b.disabled = false;
        b.textContent = prevTexts[idx];
      });
    }
  }

  window.LanMapDevicePanel.add("top", 50, {
    html(node) {
      const services = Array.isArray(node.services) ? node.services : [];
      const candidatePorts = (node.ports || []).filter(p => PROBE_PORTS.has(Number(p)));

      const svcRowsHtml = services.length
        ? services.map(raw => {
            const s = node.online === false ? { ...raw, ok: false, statusCode: null, latencyMs: null } : raw; // the last answer says nothing about now
            const stText = s.ok
              ? (s.statusCode ? `HTTP ${s.statusCode}` : t("ui.svcUpWord", "up"))
              : (s.statusCode ? `HTTP ${s.statusCode}` : t("ui.svcDownWord", "down"));
            const latText = s.latencyMs !== null && s.latencyMs !== undefined ? `${Math.round(Number(s.latencyMs))}ms` : "";
            const certDays = s.certDaysLeft !== null && s.certDaysLeft !== undefined ? Number(s.certDaysLeft) : null;
            const warnDays = Number(window.LanMapCore?.settings?.()?.alerts?.certWarnDays) || 14;
            const certHtml = certDays !== null
              ? `<span style="color:${certDays <= 7 ? "var(--red)" : (certDays <= warnDays ? "var(--amber)" : "var(--green)")}" title="${esc(t("ui.tlsCertExpiresIn", "TLS Certificate expires in {d} day(s)").replace("{d}", String(certDays)))}">🔒${esc(daysShort(certDays))}</span>`
              : "";
            const rel = fmtRelTime(s.checkedAt);
            const fullTs = window.LanMapApp?.formatScanTime ? window.LanMapApp.formatScanTime(s.checkedAt) : (s.checkedAt || "");
            return `<div class="svc-row">
              <span style="display:flex;align-items:center;gap:6px;min-width:0">
                <span class="svc-dot ${s.ok ? "up" : "down"}"></span>
                <span style="font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(s.name || s.proto || t("ui.serviceWord", "Service"))}</span>
                <span class="hint" style="font-family:ui-monospace,Consolas,monospace">:${Number(s.port)}</span>
              </span>
              <span style="display:flex;align-items:center;gap:6px;font-size:11px;font-family:ui-monospace,Consolas,monospace;flex-shrink:0">
                ${certHtml}
                <span style="color:${s.ok ? "var(--green)" : "var(--red)"};font-weight:600">${esc(stText)}</span>
                ${latText ? `<span class="hint">${esc(latText)}</span>` : ""}
                ${rel ? `<span class="hint" title="${esc(fullTs)}">${esc(rel)}</span>` : ""}
              </span>
            </div>`;
          }).join("")
        : `<div class="hint" style="font-size:11px">${
            candidatePorts.length
              ? t("ui.probeablePortsHint", "Probeable ports detected ({ports}). Click <b>Probe Services</b> to check health.").replace("{ports}", esc(candidatePorts.join(", ")))
              : esc(t("ui.noProbedServices", "No probed services recorded on this device."))
          }</div>`;

      const catLc = String(node.category || "").toLowerCase();
      const isUnmanagedSwitch = catLc === "unmanaged_switch" || (catLc === "switch" &&
        (!window.LanMapCore.nodeIp(node) || /\bunmanaged\b/i.test(`${node.label || ""} ${node.vendor || ""} ${node.notes || ""}`)));
      return (isUnmanagedSwitch && !services.length && !candidatePorts.length) ? "" : `
        <div class="kv-box">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:2px">
            <span style="font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:0.4px">${esc(t("ui.homelabSvcHealth", "Homelab Service Health"))}</span>
            <button type="button" class="btn xs" id="btn-insp-svc-check">${esc(t("ui.probeServicesBtn", "🩺 Probe Services"))}</button>
          </div>
          <div class="link-list">${svcRowsHtml}</div>
        </div>`;
    },
    bind(q, { id }) {
      const btn = q("btn-insp-svc-check");
      btn?.addEventListener("click", () => runServiceCheck(btn, id));
    },
  });

  let svcLatPage = 1;

  let svcLatShowAll = false;

  const SVC_LAT_PAGE_SIZE = 10;

  function renderServiceLatencyCard() {
    const el = byId("stats-services-list");
    if (!el) return;
    const entries = Object.entries(serviceHistory).filter(([, arr]) => Array.isArray(arr) && arr.length);
    if (!entries.length) {
      setHtml(el, emptyHint(problem, t("ui.noServiceHistory", "Run 🩺 Probe Services to record service latency & TLS expiry.")));
      return;
    }
    const totalPages = Math.max(1, Math.ceil(entries.length / SVC_LAT_PAGE_SIZE));
    if (svcLatPage > totalPages) svcLatPage = totalPages;
    if (svcLatPage < 1) svcLatPage = 1;
    const slice = svcLatShowAll
      ? entries
      : entries.slice((svcLatPage - 1) * SVC_LAT_PAGE_SIZE, svcLatPage * SVC_LAT_PAGE_SIZE);
    const rowsHtml = slice.map(([, samples]) => {
      const last = samples[samples.length - 1];
      const vals = samples.map(s => Number(s.ms) || 0);
      const maxMs = Math.max(1, ...vals);
      const pts = vals.map((v, idx) => {
        const x = vals.length === 1 ? 28 : (idx / (vals.length - 1)) * 56;
        const y = 14 - (v / maxMs) * 12;
        return `${x.toFixed(1)},${y.toFixed(1)}`;
      }).join(" ");
      const warnDays = Number(window.LanMapCore?.settings?.()?.alerts?.certWarnDays) || 14;
      const tlsWarn = (typeof last.tlsDaysLeft === "number" && last.tlsDaysLeft < warnDays)
        ? `<span class="badge" style="color:var(--amber);border-color:var(--amber)">🔒 ${esc(daysShort(last.tlsDaysLeft))}</span>`
        : (typeof last.tlsDaysLeft === "number" ? `<span class="hint">🔒 ${esc(daysShort(last.tlsDaysLeft))}</span>` : "");
      return `<div class="event-row" style="justify-content:space-between;gap:8px">
        <div style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">
          <span style="color:${last.ok ? "var(--green)" : "var(--red)"}">●</span>
          <b>${esc(last.label)}</b> · ${esc(last.name)} <span class="hint">(:${esc(last.port)})</span>
        </div>
        <div style="display:flex;align-items:center;gap:6px;flex-shrink:0">
          ${tlsWarn}
          <svg width="56" height="16" viewBox="0 0 56 16"><polyline fill="none" stroke="${last.ok ? "#38bdf8" : "#ef4444"}" stroke-width="1.5" points="${pts}"/></svg>
          <span class="hint" style="min-width:38px;text-align:right">${last.ok && last.ms != null ? `${esc(last.ms)}ms` : "—"}</span>
        </div>
      </div>`;
    }).join("");
    const pagerHtml = entries.length > SVC_LAT_PAGE_SIZE
      ? `<div style="display:flex;align-items:center;justify-content:space-between;gap:6px;margin-top:8px;padding-top:6px;border-top:1px solid var(--border);font-size:11.5px">
          <div style="display:flex;align-items:center;gap:6px">
            ${svcLatShowAll ? "" : `<button type="button" class="btn xs" id="svc-lat-prev" ${svcLatPage <= 1 ? "disabled" : ""}>◀</button>
            <span class="hint">${esc(t("ui.v27SvcPage", "Page"))} ${svcLatPage} / ${totalPages} (${entries.length})</span>
            <button type="button" class="btn xs" id="svc-lat-next" ${svcLatPage >= totalPages ? "disabled" : ""}>▶</button>`}
          </div>
          <button type="button" class="btn xs" id="svc-lat-all">${esc(svcLatShowAll ? t("ui.v27SvcPaginate", "10 / page") : `${t("ui.v27SvcShowAll", "Show All")} (${entries.length})`)}</button>
        </div>`
      : "";
    if (!setHtml(el, rowsHtml + pagerHtml)) return;
    el.querySelector("#svc-lat-prev")?.addEventListener("click", () => { svcLatPage = Math.max(1, svcLatPage - 1); renderServiceLatencyCard(); });
    el.querySelector("#svc-lat-next")?.addEventListener("click", () => { svcLatPage = Math.min(totalPages, svcLatPage + 1); renderServiceLatencyCard(); });
    el.querySelector("#svc-lat-all")?.addEventListener("click", () => { svcLatShowAll = !svcLatShowAll; renderServiceLatencyCard(); });
  }

  byId("btn-service-check")?.addEventListener("click", (e) => runServiceCheck(e.currentTarget));
  window.LanMapStatsView.onDraw(renderServiceLatencyCard);
  // The latencies come with the alert history (z9-alert-history.js)
  window.addEventListener("lanmap:alert-history", (e) => {
    problem = e.detail.problem;
    if (!problem) serviceHistory = e.detail.serviceHistory;
    renderServiceLatencyCard();
  });
})();
