/* Z9 Control Center — The card on Audit that tries whether the backups can be read. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson, statsCard, say, press, serverText } = window.LanMapCore;

  let _drill = null;  // the last result: it stays until the page is loaded again
  function mountDrDrillCard() {
    const card = statsCard("audit-grid", "v50-dr-drill-card");
    if (!card) return;
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>🧪 ${esc(t("v50DrTitle", "Disaster-Recovery Backup Drill & Integrity Verifier"))}</h3>
        <button type="button" class="btn xs primary" id="v50-dr-run">▶ ${esc(t("v50DrRunBtn", "Run DR Drill"))}</button>
      </div>
      <div id="v50-dr-body" class="hint" style="font-size:11.5px">${esc(t("v50DrHint", "Verify topology.json, settings.json, latest backup snapshot, and SQLite DB integrity without touching live data."))}</div>
    `;
    press(card.querySelector("#v50-dr-run"), async () => {
      say("v50-dr-body", t("v24Loading", "Loading…"));
      _drill = await fetchJson("/api/v50/dr-drill", { method: "POST", headers: authHeaders(), body: "{}" }).catch((e) => { say("v50-dr-body", `✕ ${e.message}`); return null; });
      show();
    });
    const show = () => {
      const d = _drill, body = document.getElementById("v50-dr-body");
      if (!d || !body) return;
        const col = d.ok ? "var(--green)" : "var(--amber)";
        body.innerHTML = `
          <div style="margin-bottom:6px"><span class="badge" style="color:${col};border-color:${col};font-weight:700">${esc(d.grade)} (${d.score}%)</span> <span class="hint">${esc(window.LanMapI18n?.formatTs?.(d.checkedAt) || d.checkedAt)}</span></div>
          ${(d.checks || []).map((c) => `<div style="padding:3px 0;border-bottom:1px solid var(--border);font-size:11px"><b style="color:${c.ok ? "var(--green)" : "var(--red)"}">${c.ok ? "✓" : "✕"}</b> <b>${esc(serverText(c.nameKey, c.name))}</b>: <span class="hint">${esc(serverText(c.detailKey, c.detail, c.detailParams))}</span></div>`).join("")}
        `;
    };
    show();
  }

  function boot() {
    mountDrDrillCard();
    document.getElementById("tab-audit")?.addEventListener("click", mountDrDrillCard);
    window.addEventListener("lanmap:langchange", mountDrDrillCard);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 260));
  else setTimeout(boot, 260);
})();
