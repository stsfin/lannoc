/* Z9 Control Center — The card ISP Outage & SLA Dispute Evidence Pack on the Audit page. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson } = window.LanMapCore;

  async function mountIspSlaCard() {
    const grid = document.getElementById("audit-grid");
    if (!grid) return;
    let card = document.getElementById("v52-isp-sla-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v52-isp-sla-card";
      card.className = "stats-chart-card full-span";
      grid.appendChild(card);
    }
    await refreshIspSlaCard(card);
  }

  async function refreshIspSlaCard(card) {
    if (!card) return;
    let d = { config: {}, summary: {} }, failed = "";
    try { d = await fetchJson("/api/v52/isp-sla"); } catch (e) { failed = "❌ " + e.message; }
    const off = failed ? "disabled" : "";  // saving the empty fields would clear the contract
    const c = d.config || {};
    const s = d.summary || {};
    card.innerHTML = `
      <div class="v24-head" style="margin-bottom:6px">
        <h3>📡 ${esc(t("v52IspTitle", "ISP Outage & SLA Dispute Evidence Pack"))} <span class="badge" style="${s.slaMet == null ? "" : `background:${s.slaMet ? "#16a34a" : "#dc2626"};color:#fff`}">${s.uptimePct == null ? esc(t("notCheckedYet", "Not checked yet")) : `${s.uptimePct}% · SLA ${Number(c.slaTargetPct)}%`}</span></h3>
        <div style="display:flex;gap:6px;flex-wrap:wrap">
          <button type="button" class="btn xs primary" id="v52-isp-probe" ${off}>⚡ ${esc(t("v52IspProbeBtn", "Capture WAN Probe"))}</button>
          <a href="/api/v52/isp-sla/report.html" target="_blank" class="btn xs" style="text-decoration:none">🖨️ ${esc(t("v52IspPdfBtn", "Evidence PDF"))}</a>
          <a href="/api/v52/isp-sla/report.csv" class="btn xs" style="text-decoration:none">⬇ CSV</a>
          <button type="button" class="btn xs" id="v52-isp-save" ${off}>💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      </div>
      <p class="hint" style="margin-bottom:8px">${esc(t("v52IspHint", "Compile timestamped WAN ping-loss, latency, DOCSIS SNR / Fiber ONT optical dBm, and contracted-vs-actual speed proof ready to attach to ISP support tickets."))}</p>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v52-isp-name" type="text" value="${esc(c.ispName || "")}" placeholder="${esc(t("v52IspNamePh", "ISP Name (e.g. Primary Fiber / Cable ISP)"))}" style="flex:1;min-width:140px" />
        <input id="v52-isp-cid" type="text" value="${esc(c.circuitId || "")}" placeholder="${esc(t("v52IspCidPh", "Circuit / Account ID"))}" style="width:155px" />
        <input id="v52-isp-gw" type="text" value="${esc(c.wanGateway || "1.1.1.1")}" placeholder="${esc(t("v52IspGwPh", "WAN Probe Target (1.1.1.1)"))}" style="width:130px" />
        <input id="v52-isp-down" type="number" value="${c.contractDownMbps ?? ""}" placeholder="↓ Mbps" title="${esc(t("v52IspDownTip", "Contracted Down Mbps"))}" style="width:86px" />
        <input id="v52-isp-up" type="number" value="${c.contractUpMbps ?? ""}" placeholder="↑ Mbps" title="${esc(t("v52IspUpTip", "Contracted Up Mbps"))}" style="width:86px" />
        <input id="v52-isp-sla" type="number" step="0.01" value="${Number(c.slaTargetPct || 99.9)}" title="SLA %" style="width:74px" />
        <input id="v52-isp-dbm" type="text" value="${esc(c.opticalDbm || "")}" placeholder="ONT dBm (-18.2)" style="width:110px" />
        <input id="v52-isp-snr" type="text" value="${esc(c.docsisSnrDb || "")}" placeholder="SNR dB (39.5)" style="width:105px" />
      </div>
      <label class="check-row" style="font-size:12px;margin-bottom:6px"><input id="v52-isp-auto" type="checkbox" ${c.autoSample ? "checked" : ""} /> ${esc(t("ispAuto", "Take a sample every 10 minutes (kept for 30 days)"))}</label>
      <div class="hint" id="v52-isp-msg" style="font-size:11.5px">${failed ? `${esc(failed)} · ` : ""}${esc(t("v52IspSumm", "Samples"))}: <b>${s.sampleCount || 0}</b> · ${esc(t("v52IspLat", "Avg Latency"))}: <b>${s.avgLatencyMs == null ? "—" : `${s.avgLatencyMs} ms`}</b> · ${esc(t("v52IspOut", "Outages"))}: <b>${s.outageSamples || 0}</b></div>
    `;
    const collect = () => ({
      ispName: card.querySelector("#v52-isp-name")?.value?.trim(),
      circuitId: card.querySelector("#v52-isp-cid")?.value?.trim(),
      wanGateway: card.querySelector("#v52-isp-gw")?.value?.trim() || "1.1.1.1",
      contractDownMbps: card.querySelector("#v52-isp-down")?.value || "",
      contractUpMbps: card.querySelector("#v52-isp-up")?.value || "",
      autoSample: !!card.querySelector("#v52-isp-auto")?.checked,
      slaTargetPct: Number(card.querySelector("#v52-isp-sla")?.value || 99.9),
      opticalDbm: card.querySelector("#v52-isp-dbm")?.value?.trim(),
      docsisSnrDb: card.querySelector("#v52-isp-snr")?.value?.trim(),
    });
    card.querySelector("#v52-isp-save")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v52/isp-sla", { method: "POST", headers: authHeaders(), body: JSON.stringify(collect()) });
        window.LanMapUI?.toast?.(t("saved", "Saved"), "ok");
        await refreshIspSlaCard(card);
      } catch (err) {
        const m = card.querySelector("#v52-isp-msg");
        if (m) m.textContent = `❌ ${err.message || err}`;
      }
    });
    card.querySelector("#v52-isp-probe")?.addEventListener("click", async () => {
      const btn = card.querySelector("#v52-isp-probe");
      const m = card.querySelector("#v52-isp-msg");
      if (btn) btn.disabled = true;
      let pct = 12;
      const setProg = (p, label) => {
        if (!m) return;
        m.innerHTML = `<div style="display:flex;align-items:center;gap:8px;width:100%">
          <span>${esc(label)} (${p}%)</span>
          <div style="flex:1;max-width:220px;height:6px;background:var(--panel2,#1e293b);border-radius:999px;overflow:hidden;border:1px solid var(--border,#334155)">
            <div style="width:${p}%;height:100%;background:var(--accent,#38bdf8);transition:width .25s ease"></div>
          </div>
        </div>`;
      };
      setProg(12, t("v52IspSaving", "Saving WAN probe target…"));
      const progTimer = setInterval(() => {
        pct = Math.min(92, pct + 9);
        setProg(pct, t("v52IspProbing", "Probing WAN gateway & measuring latency…"));
      }, 450);
      try {
        const ctrl = typeof AbortController !== "undefined" ? new AbortController() : null;
        const kill = ctrl ? setTimeout(() => ctrl.abort(), 15000) : null;
        try {
          await fetchJson("/api/v52/isp-sla", { method: "POST", headers: authHeaders(), body: JSON.stringify(collect()), signal: ctrl?.signal });
          setProg(40, t("v52IspProbing", "Probing WAN gateway & measuring latency…"));
          await fetchJson("/api/v52/isp-sla/probe", { method: "POST", headers: authHeaders(), body: "{}", signal: ctrl?.signal });
        } finally {
          if (kill) clearTimeout(kill);
        }
        clearInterval(progTimer);
        setProg(100, t("v52IspProbeDone", "WAN probe complete"));
        await refreshIspSlaCard(card);
      } catch (err) {
        clearInterval(progTimer);
        const msg = err?.name === "AbortError" ? t("v52IspProbeTimeout", "WAN probe timed out (15s)") : (err?.message || String(err));
        if (m) m.innerHTML = `<span style="color:var(--red,#ef4444)">❌ ${esc(msg)}</span>`;
      } finally {
        if (btn) btn.disabled = false;
      }
    });
  }

  function boot() {
    mountIspSlaCard();
    document.getElementById("tab-audit")?.addEventListener("click", () => setTimeout(mountIspSlaCard, 140));
    window.addEventListener("lanmap:signed-in", mountIspSlaCard);
    window.addEventListener("lanmap:langchange", mountIspSlaCard);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 800));
  else setTimeout(boot, 800);
})();
