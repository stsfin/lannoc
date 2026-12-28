/* Z9 Control Center — The card with planned and made changes, on Audit. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchOk, statsCard, loadCard, drawCard, moreRows, askDelete, cardFail } = window.Z9Core;

  async function mountChangesCard(fresh) {
    const card = statsCard("audit-grid", "v46-changes-card");
    if (!card) return;
    let d = { changes: [] };
    d = await loadCard(card, "/api/v46/changes", d);
    if (!d) return;
    const rows = (d.changes || []).slice(0, 20).map((c) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:5px 8px;border:1px solid var(--border);border-radius:7px;font-size:11.5px">
        <div style="min-width:0;flex:1">
          <b>${esc(c.id)}</b> · ${esc(c.title)} <span class="badge">${esc(({ Completed: t("changeLogCompleted", "Completed"), Planned: t("changeLogPlanned", "Planned"), "In Progress": t("searchAllStInProgress", "In Progress"), "Rolled Back": t("remCfgStRolledBack", "Rolled Back") })[c.status] || c.status)}</span> <span class="hint">${esc(c.device)}</span>
          <div class="hint" style="font-size:10.5px">${esc(c.category)} · 🗺 #${esc(c.snapshotHash)} (${esc(c.snapshotNodes)}) · ${esc((window.Z9I18n?.formatTs?.(c.ts) ?? (c.ts || "").slice(0, 16).replace("T", " ")))}</div>
        </div>
        <button type="button" class="btn xs danger v46-chg-del" data-id="${esc(c.id)}" data-name="${esc(c.title)}">✕</button>
      </div>`).join("") + moreRows((d.changes || []).length, 20);
    drawCard(card, `
      <div class="settings-card-head"><h3>📋 ${esc(t("changeLogTitle", "Change-Request / ITIL Log"))}</h3></div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v46-chg-title" type="text" placeholder="${esc(t("commonColName", "Name"))}" style="flex:1.5;min-width:160px" />
        <input id="v46-chg-dev" type="text" placeholder="${esc(t("cableDeviceLbl", "Device"))}" style="width:105px" />
        <select id="v46-chg-st" class="btn xs"><option value="Completed">${esc(t("changeLogCompleted", "Completed"))}</option><option value="Planned">${esc(t("changeLogPlanned", "Planned"))}</option><option value="In Progress">${esc(t("searchAllStInProgress", "In Progress"))}</option><option value="Rolled Back">${esc(t("remCfgStRolledBack", "Rolled Back"))}</option></select>
        <button type="button" class="btn xs primary" id="v46-chg-add">＋</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:4px;max-height:200px;overflow:auto">${rows || `<div class="hint">${esc(t("changeLogEmpty", "No change tickets logged yet."))}</div>`}</div>
    `, fresh);
    card.querySelector("#v46-chg-add")?.addEventListener("click", async () => {
      try {
        await fetchOk("/api/v46/changes", {
          method: "POST", headers: authHeaders(),
          body: JSON.stringify({
            title: card.querySelector("#v46-chg-title")?.value?.trim(),
            device: card.querySelector("#v46-chg-dev")?.value?.trim(),
            status: card.querySelector("#v46-chg-st")?.value || "Completed",
          }),
        });
        mountChangesCard(true);
      } catch (e) { cardFail(card, e); }
    });
    card.querySelectorAll(".v46-chg-del").forEach((b) => b.addEventListener("click", async () => {
      if (!(await askDelete(b.dataset.name))) return;
      try { await fetchOk("/api/v46/changes/delete", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: b.dataset.id }) }); mountChangesCard(); } catch (e) { cardFail(card, e); }
    }));
  }

  function boot() {
    mountChangesCard();
    document.getElementById("tab-audit")?.addEventListener("click", mountChangesCard);
    window.addEventListener("z9:signed-in", mountChangesCard);
    window.addEventListener("z9:langchange", mountChangesCard);
  }

  boot();
})();
