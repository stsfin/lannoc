/* Z9 Control Center — Speed tests of the internet connection, a tab of the operations hub: measured against what the contract promises. */
(() => {
  "use strict";

  const { t, esc, toast, rmmHeaders, fetchJson, postJson, drawCard, press } = window.LanMapCore;
  const { ops } = window.LanNocRmmHubs;
  const URL = "/api/v56/wan-speedtest";
  const gradePill = (g) => (/^A/.test(g || "") ? "ok" : (/^[BC]/.test(g || "") ? "warn" : "err"));

  // The last 24 tests, the oldest on the left
  function chart(hist, cfg) {
    const pts = hist.slice(0, 24).reverse();
    if (pts.length < 2) return "";
    const W = 560, H = 120, pad = 12;
    const maxY = Math.max(Number(cfg.contracted_down_mbps || 100), ...pts.map((p) => Math.max(Number(p.down_mbps || 0), Number(p.up_mbps || 0))), 10);
    const sx = (i) => pad + (i / (pts.length - 1)) * (W - pad * 2);
    const sy = (v) => H - pad - (Math.max(0, Number(v || 0)) / maxY) * (H - pad * 2);
    const dPath = pts.map((p, i) => `${i === 0 ? "M" : "L"}${sx(i).toFixed(1)},${sy(p.down_mbps).toFixed(1)}`).join(" ");
    const uPath = pts.map((p, i) => `${i === 0 ? "M" : "L"}${sx(i).toFixed(1)},${sy(p.up_mbps).toFixed(1)}`).join(" ");
    const slaY = sy((Number(cfg.contracted_down_mbps || 100) * Number(cfg.sla_min_pct || 80)) / 100);
    return `<div style="margin-bottom:10px;padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
      <svg viewBox="0 0 ${W} ${H}" style="width:100%;max-height:130px;display:block">
        <line x1="${pad}" y1="${slaY.toFixed(1)}" x2="${W - pad}" y2="${slaY.toFixed(1)}" stroke="#f59e0b" stroke-dasharray="4 4" stroke-width="1" opacity="0.7" />
        <path d="${dPath}" fill="none" stroke="#38bdf8" stroke-width="2" />
        <path d="${uPath}" fill="none" stroke="#10b981" stroke-width="2" />
      </svg>
      <div style="display:flex;gap:12px;font-size:11px;opacity:.8;margin-top:4px">
        <span style="color:var(--accent)">● ${esc(t("v2517DownMbps", "Download Mbps"))}</span>
        <span style="color:var(--green)">● ${esc(t("v2517UpMbps", "Upload Mbps"))}</span>
        <span style="color:var(--amber)">--- ${esc(t("v2517SlaTarget", "SLA Target"))} (${Math.round((Number(cfg.contracted_down_mbps || 100) * Number(cfg.sla_min_pct || 80)) / 100)} Mbps)</span>
      </div>
    </div>`;
  }

  async function render(box, again, fresh) {
    const data = await fetchJson(URL, { headers: rmmHeaders() });
    const cfg = data.config || {};
    const sum = data.summary || {};
    const hist = data.history || [];
    const latest = sum.latest || null;
    drawCard(box, `
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px">
        <div>
          <strong>${esc(t("v2517WanTitle", "Scheduled WAN Speedtest, Bufferbloat & ISP SLA Tracker"))}</strong>
          ${latest?.grade ? `<span class="v24-pill ${gradePill(latest.grade)}" style="margin-left:6px;font-size:10.5px">${esc(t("v2517BloatGrade", "Bufferbloat"))}: ${esc(latest.grade)} (+${Number(latest.bloat_ms || 0)}ms)</span>` : ""}
          ${sum.sla_compliance_pct != null ? `<span class="v24-pill ${sum.sla_compliance_pct >= 95 ? "ok" : "warn"}" style="margin-left:4px;font-size:10.5px">SLA: ${Number(sum.sla_compliance_pct)}%</span>` : ""}
        </div>
        <button type="button" class="btn xs primary" id="v2517-run">${esc(t("v2517RunNow", "Run Speedtest Now"))}</button>
      </div>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(135px,1fr));gap:8px;padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);margin-bottom:10px;font-size:12px">
        <label style="display:flex;flex-direction:column;gap:2px"><span class="hint" style="margin:0">${esc(t("v2517IspName", "ISP / Link Name"))}</span><input id="v2517-isp" type="text" value="${esc(cfg.isp_name ?? "Primary WAN")}" /></label>
        <label style="display:flex;flex-direction:column;gap:2px"><span class="hint" style="margin:0">${esc(t("v2517ContractDown", "Contracted Down (Mbps)"))}</span><input id="v2517-cdown" type="number" value="${Number(cfg.contracted_down_mbps ?? 100)}" min="1" /></label>
        <label style="display:flex;flex-direction:column;gap:2px"><span class="hint" style="margin:0">${esc(t("v2517ContractUp", "Contracted Up (Mbps)"))}</span><input id="v2517-cup" type="number" value="${Number(cfg.contracted_up_mbps ?? 50)}" min="1" /></label>
        <label style="display:flex;flex-direction:column;gap:2px"><span class="hint" style="margin:0">${esc(t("v2517SlaMin", "SLA Min %"))}</span><input id="v2517-sla" type="number" value="${Number(cfg.sla_min_pct ?? 80)}" min="10" max="100" /></label>
        <label style="display:flex;flex-direction:column;gap:2px"><span class="hint" style="margin:0">${esc(t("v2517IntervalH", "Schedule (hours)"))}</span><input id="v2517-int" type="number" value="${Number(cfg.interval_hours ?? 6)}" min="1" max="168" /></label>
        <div style="display:flex;flex-direction:column;justify-content:flex-end;gap:4px">
          <label class="check-row"><input type="checkbox" id="v2517-en" ${cfg.enabled ? "checked" : ""} /> ${esc(t("v2517AutoSched", "Auto-Schedule"))}</label>
          <button type="button" class="btn xs" id="v2517-save">${esc(t("v2517SaveCfg", "Save SLA Config"))}</button>
        </div>
      </div>
      ${chart(hist, cfg)}
      <div style="overflow:auto">
        <table class="v56-tbl" style="width:100%;font-size:12px">
          <thead><tr><th>${esc(t("v2517ColTime", "Time"))}</th><th>${esc(t("v2517DownMbps", "Download Mbps"))}</th><th>${esc(t("v2517UpMbps", "Upload Mbps"))}</th><th>${esc(t("v2517ColLatency", "Idle / Loaded / Jitter"))}</th><th>${esc(t("v2517BloatGrade", "Bufferbloat"))}</th><th>SLA</th></tr></thead>
          <tbody>
            ${hist.length ? hist.slice(0, 20).map((h) => `<tr>
              <td style="font-family:monospace;white-space:nowrap">${esc(window.LanMapI18n.formatDateTime(h.ts))}</td>
              <td><strong>${Number(h.down_mbps || 0)}</strong> Mbps <span class="hint">(${Number(h.down_pct || 0)}%)</span></td>
              <td>${h.up_mbps == null ? "—" : `<strong>${Number(h.up_mbps)}</strong> Mbps <span class="hint">(${Number(h.up_pct || 0)}%)</span>`}</td>
              <td style="font-family:monospace">${h.idle_ms ?? "—"} / ${h.loaded_ms ?? "—"} / ±${h.jitter_ms ?? "—"} ms</td>
              <td>${h.grade ? `<span class="v24-pill ${gradePill(h.grade)}" style="font-size:10.5px">${esc(h.grade)} (+${Number(h.bloat_ms || 0)}ms)</span>` : "—"}</td>
              <td><span class="v24-pill ${h.sla_ok ? "ok" : "err"}" style="font-size:10.5px">${h.sla_ok ? esc(t("v2517SlaPass", "Pass")) : esc(t("v2517SlaBreach", "Breach"))}</span></td>
            </tr>`).join("") : `<tr><td colspan="6" class="hint">${esc(t("v2517Empty", "No WAN speedtests recorded yet. Click Run Speedtest Now to measure throughput and bufferbloat."))}</td></tr>`}
          </tbody>
        </table>
      </div>`, fresh);
    const $ = (id) => box.querySelector(`#v2517-${id}`);
    press($("save"), async () => {
      await postJson(`${URL}/config`, {
        isp_name: $("isp").value,
        contracted_down_mbps: Number($("cdown").value || 100),
        contracted_up_mbps: Number($("cup").value || 50),
        sla_min_pct: Number($("sla").value || 80),
        interval_hours: Number($("int").value || 6),
        enabled: $("en").checked,
      });
      toast(t("v2517SavedToast", "WAN Speedtest & ISP SLA configuration saved."), "ok");
      await again(true);
    });
    press($("run"), async () => {
      toast(t("speedRunning", "Speed test running. It takes from 15 seconds to about two minutes."));
      await postJson(`${URL}/run`, {});
      toast(t("v2517DoneToast", "WAN speedtest complete."), "ok");
      window.dispatchEvent(new CustomEvent("lanmap:speedtest", { detail: "rmm" }));
      await again();
    });
  }

  ops.addTab("wan", () => t("v2517TabWan", "WAN Speedtest & SLA"), render, "ops_radars");
  window.LanMapHelp.registerTopic("rmm_wan", "v2517TabWan", "WAN Speedtest & SLA", [
    ["v85HelpWan1", "Run on-demand or scheduled WAN throughput and loaded-latency tests to track download/upload Mbps, jitter, and Bufferbloat grade (A+ to F)."],
    ["v85HelpWan2", "Compare measured speeds against your contracted ISP SLA to spot slowdowns over time."],
  ]);
})();
