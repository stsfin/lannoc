/* Z9 Control Center — The card with the quarantined devices on Audit. */
(() => {
  "use strict";

  const { t, esc, ico, authHeaders, fetchJson, toast, statsCard, drawCard, askDelete } = window.LanMapCore;

  const FIELD = "padding:4px 8px;font-size:11.5px;background:var(--surface);color:var(--text);border:1px solid var(--border);border-radius:7px";

  async function mountQuarantineCard(fresh) {
    const card = statsCard("audit-grid", "v50-quarantine-card");
    if (!card) return;
    let items = [], problem = "";
    try { items = (await fetchJson("/api/v50/quarantine")).quarantined || []; } catch (e) { problem = e.message; }
    const when = (ts) => window.LanMapI18n?.formatTs?.(ts) || ts || "";
    const rows = items.map((q) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 0;border-bottom:1px solid var(--border);font-size:11.5px">
        <span><b>${esc(q.ip || q.mac)}</b> <span class="hint">${esc([q.reason, when(q.createdAt)].filter(Boolean).join(" · "))}</span></span>
        <button type="button" class="btn xs v50-q-rel" data-t="${esc(q.ip || q.mac)}">${esc(t("v50QuarRelease", "Remove"))}</button>
      </div>
    `).join("");
    drawCard(card, `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>${ico("shield", 15)} ${esc(t("v50QuarTitle", "Quarantine list"))} <span class="badge">${items.length}</span></h3>
      </div>
      <p class="hint" style="margin:0 0 6px;font-size:11.5px">${esc(t("v50QuarHint", "Devices to keep an eye on. This is only a list: Z9 does not block them on the router or the switch yet."))}</p>
      <form id="v50-q-form" style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:6px">
        <input name="target" id="v50-q-target" type="text" required placeholder="${esc(t("v50QuarTarget", "IP or MAC address"))}" aria-label="${esc(t("v50QuarTarget", "IP or MAC address"))}" style="flex:1;min-width:130px;${FIELD}" />
        <input name="reason" id="v50-q-reason" type="text" maxlength="160" placeholder="${esc(t("v68LogReason", "Reason"))}" aria-label="${esc(t("v68LogReason", "Reason"))}" style="flex:1;min-width:130px;${FIELD}" />
        <button type="submit" class="btn xs primary">＋ ${esc(t("v50QuarAdd", "Add to the list"))}</button>
      </form>
      <div style="max-height:140px;overflow:auto">${problem ? `<div class="hint">✕ ${esc(problem)}</div>` : (rows || `<div class="hint">${esc(t("v50QuarEmpty", "The list is empty."))}</div>`)}</div>
    `, fresh === true);
    const send = async (body) => {
      try {
        await fetchJson("/api/v50/quarantine", { method: "POST", headers: authHeaders(), body: JSON.stringify(body) });
        mountQuarantineCard(!body.release);
      } catch (e) { toast(e.message, "err"); }
    };
    card.querySelector("#v50-q-form").addEventListener("submit", (ev) => {
      ev.preventDefault();
      send(Object.fromEntries(new FormData(ev.target)));
    });
    card.querySelectorAll(".v50-q-rel").forEach((b) => b.addEventListener("click", async () => {
      if (await askDelete(b.dataset.t)) send({ target: b.dataset.t, release: true });
    }));
  }

  function boot() {
    mountQuarantineCard();
    document.getElementById("tab-audit")?.addEventListener("click", mountQuarantineCard);
    window.addEventListener("lanmap:signed-in", mountQuarantineCard);
    window.addEventListener("lanmap:langchange", mountQuarantineCard);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 260));
  else setTimeout(boot, 260);
})();
