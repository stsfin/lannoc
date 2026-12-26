/* Z9 Control Center — The alerts that were sent, on Stats, with the button that marks one as seen. */
(() => {
  "use strict";

  const { t, esc, postJson, serverText, setHtml, emptyHint } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);

  let cachedAlertsHistory = [];
  let problem = "";

  async function fetchAlertHistory() {
    let serviceHistory = {};
    try {
      const res = await window.LanMapCore.fetchOk("/api/alerts/history");
      cachedAlertsHistory = Array.isArray(res.alerts) ? res.alerts : [];
      serviceHistory = (res.serviceHistory && typeof res.serviceHistory === "object") ? res.serviceHistory : {};
      problem = "";
    } catch (err) {
      problem = err.message;
    }
    window.dispatchEvent(new CustomEvent("lanmap:alert-history", { detail: { serviceHistory, problem } }));
    renderAlertHistoryCard();
  }

  function renderAlertHistoryCard() {
    const el = byId("stats-alerts-list");
    if (!el) return;
    if (!cachedAlertsHistory.length) {
      setHtml(el, emptyHint(problem, t("ui.noAlertsHistory", "No webhook alerts recorded yet.")));
      return;
    }
    const drawn = setHtml(el, cachedAlertsHistory.slice(0, 30).map(al => {
      const tsStr = window.LanMapI18n?.formatDateTime?.(al.ts) || String(al.ts || "").replace("T", " ").slice(0, 19);
      const statusBadge = al.ok
        ? `<span class="badge ok">${esc(t("ui.sentWord", "Sent"))}</span>`
        : `<span class="badge" style="color:var(--red)">${esc(t("ui.failedWord", "Failed"))}</span>`;
      const ackBtn = al.acked
        ? `<span class="hint">✓ ${esc(t("ui.ackedWord", "Acked"))}</span>`
        : `<button type="button" class="btn xs btn-ack-alert" data-aid="${esc(al.id)}">✅ ${esc(t("ui.ackBtn", "Ack"))}</button>`;
      return `<div class="event-row" style="justify-content:space-between;gap:8px;align-items:flex-start">
        <div style="min-width:0">
          <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
            ${statusBadge}
            <span class="badge">${esc(al.provider || "webhook")}</span>
            <b>${esc(al.label || al.kind || "")}</b>
            <span class="hint">${esc(tsStr)}</span>
          </div>
          <div class="hint" style="margin-top:2px">${esc(al.message || "")}</div>
          ${al.ok || !al.info ? "" : `<div class="hint" style="color:var(--red)">${esc(serverText(al.infoKey, al.info, al.infoParams))}</div>`}
        </div>
        <div style="flex-shrink:0">${ackBtn}</div>
      </div>`;
    }).join(""));
    if (drawn) el.querySelectorAll(".btn-ack-alert").forEach(btn => {
      btn.addEventListener("click", async () => {
        try {
          await postJson("/api/alerts/ack", { id: btn.dataset.aid });
          await fetchAlertHistory();
        } catch (err) {
          window.LanMapApp?.flashBanner?.(`⚠ ${err.message}`, 4000);
        }
      });
    });
  }

  byId("btn-refresh-alerts")?.addEventListener("click", () => fetchAlertHistory());
  window.LanMapStatsView.onDraw(renderAlertHistoryCard);
  window.addEventListener("lanmap:history", fetchAlertHistory);

  window.LanMapAlertHistory = { load: fetchAlertHistory };
})();
