/* Z9 Control Center — The internet speed card on Stats: runs a test and shows the last ones. */
(() => {
  "use strict";

  const { t, esc, errorFrom } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);

  async function refreshIspSpeedCard(runNow = false) {
    const bodyEl = byId("stats-isp-body");
    const btn = byId("btn-run-isp-speed");
    const warn = (text) => `<div style="color:var(--amber);font-size:11.5px;margin-top:4px">${esc(text)}</div>`;
    if (btn && runNow) { btn.disabled = true; btn.textContent = t("ui.testingBtn", "⏳ Testing…"); }
    try {
      const resp = await fetch("/api/isp-speedtest", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: runNow ? "run" : "history" })
      });
      const res = await resp.json().catch(() => ({ ok: false }));
      const problem = !resp.ok || res.ok === false ? errorFrom(res, resp.status).message : "";
      const hist = Array.isArray(res.history) ? res.history : [];
      if (bodyEl && (hist.length || resp.ok)) {
        if (!hist.length) {
          bodyEl.innerHTML = problem ? warn(problem) : `<div class="hint">${esc(t("ui.noIspSamples", "No ISP speedtest samples yet. Click ⚡ Run Speedtest."))}</div>`;
        } else {
          const latest = hist[hist.length - 1];
          const maxM = Math.max(10, ...hist.map(h => Number(h.mbps) || 0));
          const pts = hist.map((h, i) => {
            const x = hist.length === 1 ? 110 : Math.round((i / (hist.length - 1)) * 220);
            const y = Math.round(42 - ((Number(h.mbps) || 0) / maxM) * 36);
            return `${x},${y}`;
          }).join(" ");
          const ulStr = latest.uploadMbps != null ? ` / ↑ ${esc(latest.uploadMbps)}` : "";
          const srvStr = latest.server ? ` · ${esc(latest.server)}` : "";
          bodyEl.innerHTML =
            `<div style="display:flex;justify-content:space-between;align-items:baseline;gap:8px;flex-wrap:wrap;margin-bottom:4px"><span style="font-size:17px;font-weight:700;color:var(--green)">↓ ${esc(latest.mbps)}${ulStr} Mbps</span><span class="hint">${esc(latest.latencyMs ?? "—")} ms${srvStr} · ${hist.length} ${esc(t("ui.samplesUnit", "sample(s)"))}</span></div>` +
            `<svg viewBox="0 0 220 46" style="width:100%;height:46px"><polyline fill="none" stroke="var(--accent)" stroke-width="2" points="${pts}"/></svg>` +
            `<div class="hint" style="font-size:11px">${esc(window.LanMapI18n.formatDateTime(latest.ts))}</div>` + (problem ? warn(problem) : "");
        }
      }
      if (runNow) window.dispatchEvent(new CustomEvent("lanmap:speedtest", { detail: "isp" }));
    } catch (err) {
      if (bodyEl && runNow) bodyEl.insertAdjacentHTML("beforeend", warn(err.message));
    } finally {
      if (btn && btn.isConnected && runNow) { btn.disabled = false; btn.textContent = t("ui.runSpeedtestBtn", "⚡ Run Speedtest"); window.LanMapIcons?.applyIcons?.(); }
    }
  }

  // Every speed test lands in one history: when one card has a new result, the others show it too.
  window.addEventListener("lanmap:speedtest", (e) => { if (e.detail !== "isp") refreshIspSpeedCard(false); });
  window.addEventListener("lanmap:ready", () => refreshIspSpeedCard(false));
  byId("btn-run-isp-speed")?.addEventListener("click", () => refreshIspSpeedCard(true));
})();
