/* Z9 Control Center — The card with the response times of targets you add yourself, on Stats. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchOk, statsCard, loadCard, drawCard, askDelete, cardFail } = window.LanMapCore;

  async function mountPingMatrixCard(fresh) {
    const card = statsCard("stats-grid", "v46-ping-matrix-card");
    if (!card) return;
    let d = { targets: [] };
    d = await loadCard(card, "/api/v46/ping-matrix", d);
    if (!d) return;
    const tiles = (d.targets || []).map((tg) => {
      const ms = tg.ms === null ? null : tg.avgMs;  // null: the newest sample got no answer
      const bg = ms == null ? "var(--surface,#0b1120)" : (ms < 25 ? "rgba(34,197,94,.18)" : (ms < 75 ? "rgba(245,158,11,.18)" : "rgba(239,68,68,.20)"));
      return `<div style="padding:8px;border:1px solid var(--border);border-radius:8px;background:${bg};font-size:11.5px;position:relative">
        <div style="display:flex;justify-content:space-between;align-items:center"><b>${esc(tg.name)}</b><button type="button" class="btn xs danger v46-pm-del" data-id="${esc(tg.id)}" data-name="${esc(tg.name)}" style="padding:1px 5px">✕</button></div>
        <div class="hint" style="font-size:10.5px">${esc([tg.host, tg.region].filter(Boolean).join(" · "))}</div>
        <div style="margin-top:4px;font-weight:700;font-size:13px">${ms != null ? `${ms} ms <span class="hint" style="font-weight:400;font-size:10.5px">${tg.jitterMs == null ? "" : `±${tg.jitterMs}ms · `}${tg.lossPct}% ${esc(t("digestLossWord", "loss"))}</span>` : (tg.lossPct == null ? "—" : `${tg.lossPct}% ${esc(t("digestLossWord", "loss"))}`)}</div>
      </div>`;
    }).join("");
    drawCard(card, `
      <div class="settings-card-head">
        <h3>🎮 ${esc(t("v46PingMatrixTitle", "Latency & Cloud / Game-Server Matrix"))}</h3>
        <button type="button" class="btn xs" id="v46-pm-run">▶ ${esc(t("v46PingRunBtn", "Ping All"))}</button>
      </div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v46-pm-name" type="text" placeholder="${esc(t("v259ColName", "Name"))}" style="flex:1;min-width:110px" />
        <input id="v46-pm-host" type="text" placeholder="1.1.1.1" style="flex:1;min-width:110px" />
        <input id="v46-pm-reg" type="text" placeholder="${esc(t("v47RegionLbl", "Region"))}" style="width:85px" />
        <button type="button" class="btn xs primary" id="v46-pm-add">＋</button>
      </div>
      <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(165px,1fr));gap:7px">${tiles}</div>
    `, fresh);
    card.querySelector("#v46-pm-add")?.addEventListener("click", async () => {
      try {
        await fetchOk("/api/v46/ping-matrix", {
          method: "POST", headers: authHeaders(),
          body: JSON.stringify({
            name: card.querySelector("#v46-pm-name")?.value?.trim(),
            host: card.querySelector("#v46-pm-host")?.value?.trim(),
            region: card.querySelector("#v46-pm-reg")?.value?.trim(),
          }),
        });
        mountPingMatrixCard(true);
      } catch (e) { cardFail(card, e); }
    });
    card.querySelector("#v46-pm-run")?.addEventListener("click", async () => {
      try { await fetchOk("/api/v46/ping-matrix/run", { method: "POST", headers: authHeaders(), body: "{}" }); mountPingMatrixCard(); } catch (e) { cardFail(card, e); }
    });
    card.querySelectorAll(".v46-pm-del").forEach((b) => b.addEventListener("click", async () => {
      if (!(await askDelete(b.dataset.name))) return;
      try { await fetchOk("/api/v46/ping-matrix/delete", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: b.dataset.id }) }); mountPingMatrixCard(); } catch (e) { cardFail(card, e); }
    }));
  }

  function boot() {
    mountPingMatrixCard();
    document.getElementById("tab-stats")?.addEventListener("click", mountPingMatrixCard);
    window.addEventListener("lanmap:signed-in", mountPingMatrixCard);
    window.addEventListener("lanmap:langchange", mountPingMatrixCard);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 650));
  else setTimeout(boot, 650);
})();
