/* Z9 Control Center — The card ISP SLA Scorecard & Outage Log on the Audit page. */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, fetchJson, addStatsCard } = window.LanMapCore;

  let lastSlaData = null;

  function mount() {
    addStatsCard("v25-sla-card", `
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
    `, "audit-grid");
    document.getElementById("v25-refresh-sla")?.addEventListener("click", loadSlaCard);
    document.getElementById("v25-save-sla")?.addEventListener("click", saveSlaConfig);
    document.getElementById("v25-export-sla")?.addEventListener("click", exportSlaReport);
    loadSlaCard();
  }

  async function loadSlaCard() {
    const body = document.getElementById("v25-sla-body");
    if (!body) return;
    const save = document.getElementById("v25-save-sla");
    save.disabled = true;  // until the saved values are in the fields
    try {
      const j = await fetchJson("/api/v25/isp-sla");
      save.disabled = false;
      lastSlaData = j;
      if (j.config) {
        const ispEl = document.getElementById("v25-sla-isp");
        const dnEl = document.getElementById("v25-sla-down");
        const upEl = document.getElementById("v25-sla-up");
        const tgEl = document.getElementById("v25-sla-target");
        if (ispEl && !ispEl.value) ispEl.value = j.config.ispName || "";
        if (dnEl && !dnEl.value) dnEl.value = j.config.planDownMbps || "";
        if (upEl && !upEl.value) upEl.value = j.config.planUpMbps || "";
        if (tgEl && !tgEl.value) tgEl.value = j.config.slaTargetPct || 99.5;
      }
      const pct = (v) => (v == null ? "" : ` (${v}%)`);
      const statusPill = j.uptimePct == null
        ? `<span class="v24-pill">${esc(t("ispNoData", "No measurements yet. Z9 follows the internet connection or modem on the map."))}</span>`
        : j.slaMet
        ? `<span class="v24-pill ok">✓ ${esc(t("v25SlaMet", "SLA Met"))} (${j.uptimePct}%)</span>`
        : `<span class="v24-pill err">⚠ ${esc(t("v25SlaMissed", "SLA Missed"))} (${j.uptimePct}%)</span>`;
      const speedLine = (j.avgDownMbps != null || j.avgUpMbps != null)
        ? `${esc(t("ispSpeedAvg", "Average of {n} speed tests", { n: j.speedTests }))}: ⬇ ${j.avgDownMbps ?? "—"} Mbps${pct(j.downCompliancePct)} · ⬆ ${j.avgUpMbps ?? "—"} Mbps${pct(j.upCompliancePct)}`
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
        headers: authHeaders(),
        body: JSON.stringify({
          ispName: document.getElementById("v25-sla-isp")?.value || "",
          planDownMbps: Number(document.getElementById("v25-sla-down")?.value) || null,
          planUpMbps: Number(document.getElementById("v25-sla-up")?.value) || null,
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
    const pct = (v) => (v == null ? "" : ` (${v}%)`);
    const when = (ts) => window.LanMapI18n?.formatDateTime?.(ts) || ts;
    const lines = [
      `# ${t("v25SlaTitle", "ISP SLA Scorecard & Outage Log")} — ${j.config?.ispName || "ISP"}`,
      `- ${t("v24ColDate", "Date")}: ${when(j.generatedAt)}`,
      `- ${t("v25SlaPlanLbl", "Contracted Plan")}: ${j.config?.planDownMbps ?? "—"} / ${j.config?.planUpMbps ?? "—"} Mbps (SLA ${j.config?.slaTargetPct}%)`,
      `- ${t("v25UptimeLbl", "30-Day Uptime")}: ${j.uptimePct == null ? t("noDataShort", "no data") : `${j.uptimePct}% (${j.slaMet ? t("v25SlaMet", "SLA Met") : t("v25SlaMissed", "SLA Missed")})`}`,
      `- ${t("v25OutagesLbl", "Outages")}: ${j.outageCount || 0}`,
      j.speedTests ? `- ${t("ispSpeedAvg", "Average of {n} speed tests", { n: j.speedTests })}: ⬇ ${j.avgDownMbps ?? "—"} Mbps${pct(j.downCompliancePct)} · ⬆ ${j.avgUpMbps ?? "—"} Mbps${pct(j.upCompliancePct)} · ${j.avgLatencyMs ?? "—"} ms` : "",
      "",
      `## ${t("v25OutagesLbl", "Outages")}`,
      ...(j.outages || []).map((o) => `- ${when(o.ts)} – ${o.until ? when(o.until) : t("incGoing", "still going")}: ${o.label}`),
    ].filter((x) => x !== "");
    const blob = new Blob([lines.join("\n")], { type: "text/markdown;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `isp-sla-report-${new Date().toISOString().slice(0, 10)}.md`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }

  function boot() {
    mount();
    window.addEventListener("lanmap:signed-in", loadSlaCard);
    window.addEventListener("lanmap:langchange", () => {
      document.getElementById("v25-sla-card")?.remove();
      mount();
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 500));
  else setTimeout(boot, 500);
})();
