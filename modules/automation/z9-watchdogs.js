/* Z9 Control Center — The card Synthetic Endpoint & API Watchdog on the Stats page. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchOk, loadCard, askDelete } = window.LanMapCore;

  async function mountWatchdogCard() {
    const grid = document.getElementById("stats-grid");
    if (!grid) return;
    let card = document.getElementById("v45-watchdog-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "stats-chart-card";
      card.id = "v45-watchdog-card";
      grid.appendChild(card);
    }
    let data = { watchdogs: [] };
    data = await loadCard(card, "/api/v45/watchdogs", data);
    if (!data) return;
    const rows = (data.watchdogs || []).map((w) => {
      const spark = (w.history || []).slice(-12).map((h) =>
        `<span title="${h.ms}ms (${h.status})" style="display:inline-block;width:5px;height:${Math.max(4, Math.min(18, Math.round((h.ms || 10) / 25)))}px;border-radius:2px;background:${h.ok ? "#22c55e" : "#ef4444"}"></span>`
      ).join("");
      const st = w.lastOk === true
        ? `<span class="badge ok">✓ ${w.lastStatus} · ${w.lastLatencyMs}ms</span>`
        : (w.lastOk === false ? `<span class="badge" style="background:rgba(239,68,68,.18);color:var(--red)">✕ ${esc(w.lastError || w.lastStatus)}</span>` : `<span class="badge">•</span>`);
      return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 8px;border:1px solid var(--border);border-radius:8px;font-size:12px">
        <div style="min-width:0;flex:1">
          <b>${esc(w.name)}</b> <span class="hint">${esc(w.url)}</span>
          ${w.keyword ? `<span class="badge" style="margin-left:4px">kw:${esc(w.keyword)}</span>` : ""}
          ${w.jsonPath ? `<span class="badge" style="margin-left:4px">json:${esc(w.jsonPath)}</span>` : ""}
        </div>
        <div style="display:flex;gap:4px;align-items:flex-end">${spark}</div>
        <div style="display:flex;gap:5px;align-items:center">${st}
          <button type="button" class="btn xs danger v45-wd-del" data-id="${esc(w.id)}" data-name="${esc(w.name)}">✕</button>
        </div>
      </div>`;
    }).join("");

    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🩺 ${esc(t("v45WatchdogTitle", "Synthetic Endpoint & API Watchdog"))}</h3>
        <button type="button" class="btn xs" id="v45-wd-run">▶ ${esc(t("v45RunChecksBtn", "Run Checks"))}</button>
      </div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v45-wd-name" type="text" placeholder="${esc(t("v259ColName", "Name"))}" style="flex:1;min-width:120px" />
        <input id="v45-wd-url" type="text" placeholder="http://192.168.0.50:8123/api/" style="flex:1.4;min-width:160px" />
        <input id="v45-wd-status" type="number" value="200" style="width:62px" title="HTTP" />
        <input id="v45-wd-kw" type="text" placeholder="${esc(t("v45WdKwPh", "Keyword (opt)"))}" style="width:110px" />
        <input id="v45-wd-json" type="text" placeholder="json.key=ok" style="width:105px" />
        <button type="button" class="btn xs primary" id="v45-wd-add">＋</button>
      </div>
      <p class="hint" style="margin:0 0 6px">${esc(t("v45WdAuto", "Checked every 5 minutes. Two failures in a row open a ticket and send an alert."))}</p>
      <div style="display:flex;flex-direction:column;gap:5px;max-height:240px;overflow:auto">${rows || `<div class="hint">${esc(t("v45WatchdogEmpty", "No synthetic HTTP/JSON watchdogs configured yet."))}</div>`}</div>
      <div id="v45-wd-msg" class="hint" style="margin-top:5px"></div>
    `;

    const msg = card.querySelector("#v45-wd-msg");
    card.querySelector("#v45-wd-add")?.addEventListener("click", async () => {
      try {
        const res = await fetchOk("/api/v45/watchdogs", {
          method: "POST", headers: authHeaders(),
          body: JSON.stringify({
            name: card.querySelector("#v45-wd-name")?.value?.trim(),
            url: card.querySelector("#v45-wd-url")?.value?.trim(),
            expectedStatus: Number(card.querySelector("#v45-wd-status")?.value || 200),
            keyword: card.querySelector("#v45-wd-kw")?.value?.trim(),
            jsonPath: card.querySelector("#v45-wd-json")?.value?.trim(),
          }),
        });
        if (!res.ok) throw new Error(res.error);
        mountWatchdogCard();
      } catch (e) { if (msg) msg.textContent = "❌ " + e.message; }
    });
    card.querySelector("#v45-wd-run")?.addEventListener("click", async () => {
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try { await fetchOk("/api/v45/watchdogs/run", { method: "POST", headers: authHeaders(), body: "{}" }); mountWatchdogCard(); }
      catch (e) { if (msg) msg.textContent = "❌ " + e.message; }
    });
    card.querySelectorAll(".v45-wd-del").forEach((b) => b.addEventListener("click", async () => {
      if (!(await askDelete(b.dataset.name))) return;
      try { await fetchOk("/api/v45/watchdogs/delete", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: b.dataset.id }) }); mountWatchdogCard(); }
      catch (e) { if (msg) msg.textContent = "❌ " + e.message; }
    }));
  }

  function boot() {
    mountWatchdogCard();
    document.getElementById("tab-stats")?.addEventListener("click", mountWatchdogCard);
    window.addEventListener("lanmap:signed-in", mountWatchdogCard);
    window.addEventListener("lanmap:langchange", mountWatchdogCard);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 500));
  else setTimeout(boot, 500);
})();
