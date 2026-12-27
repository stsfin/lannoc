/* Z9 Control Center — The card Live Ping & Jitter Matrix on the Stats page. */
(() => {
  "use strict";

  const { t, esc, fetchJson } = window.LanMapCore;

  let _pingData = null;
  let _pingErr = "";

  function renderPingMatrixCard(d) {
    const grid = document.getElementById("stats-grid");
    if (!grid) return;
    let card = document.getElementById("v38-ping-matrix-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v38-ping-matrix-card";
      card.className = "stats-chart-card";
      grid.appendChild(card);
    }
    const rows = (d?.targets || []).map((r) => {
      const col = r.ms == null ? "var(--red)" : r.ms < 15 ? "var(--green)" : r.ms < 60 ? "var(--amber)" : "var(--red)";
      const vals = (r.history || []).map((v) => (v == null ? 0 : Number(v)));
      const maxV = Math.max(1, ...vals);
      const pts = vals.map((v, idx) => `${(vals.length <= 1 ? 24 : (idx / (vals.length - 1)) * 48).toFixed(1)},${(14 - (v / maxV) * 12).toFixed(1)}`).join(" ");
      return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:3px 0;border-bottom:1px solid var(--border);font-size:11.5px">
        <span style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap"><b>${esc(r.label)}</b> <span class="hint">(${esc(r.ip)})</span></span>
        <span style="display:flex;align-items:center;gap:6px;flex-shrink:0">
          <svg width="48" height="16" viewBox="0 0 48 16"><polyline fill="none" stroke="${col}" stroke-width="1.5" points="${pts}"/></svg>
          <span class="badge" style="color:${col};border-color:${col};min-width:52px;text-align:center">${r.ms == null ? esc(t("digestLossWord", "loss")) : `${r.ms}ms`}</span>
          <span class="hint" style="min-width:44px;text-align:right">${r.jitterMs == null ? "—" : `±${r.jitterMs}ms`}</span>
        </span>
      </div>`;
    }).join("");
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>🎯 ${esc(t("v38PingTitle", "Live Ping & Jitter Matrix"))}</h3>
        <button type="button" class="btn xs" id="v38-ping-refresh">🔄 ${esc(t("v24RefreshBtn", "Refresh"))}</button>
      </div>
      ${_pingErr ? `<div class="hint">${esc(_pingErr)}</div>` : rows || `<div class="hint">${esc(t("v24Loading", "Loading…"))}</div>`}
    `;
    card.querySelector("#v38-ping-refresh")?.addEventListener("click", refreshPingMatrix);
  }

  async function refreshPingMatrix() {
    try {
      _pingData = await fetchJson("/api/v38/ping-matrix");
      _pingErr = "";
    } catch (e) { _pingErr = "❌ " + e.message; }
    renderPingMatrixCard(_pingData);
  }

  function boot() {
    refreshPingMatrix();
    document.getElementById("tab-stats")?.addEventListener("click", refreshPingMatrix);
    window.addEventListener("lanmap:signed-in", refreshPingMatrix);
    window.addEventListener("lanmap:langchange", () => { if (_pingData) renderPingMatrixCard(_pingData); });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
