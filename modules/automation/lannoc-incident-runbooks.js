/* Z9 Control Center — The card on Audit with the open incidents, and the window for the recovery steps of each device. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson, serverText, toast, drawCard, moreRows, cardError, loadingCard, openModal } = window.LanMapCore;

  async function renderRunbooksCard(fresh) {
    const grid = document.getElementById("audit-grid") || document.getElementById("stats-grid");
    if (!grid) return;
    const titleHtml = `🧾 ${esc(t("v42RunbooksTitle", "Incident Timeline & Runbooks"))}`;
    const card = loadingCard(grid, "v42-runbooks-card", titleHtml);
    try {
      // Incidents come from the incident log (incidents.json), the same list as the Audit incident timeline.
      const [d, il] = await Promise.all([fetchJson("/api/v42/runbooks"), fetchJson("/api/v28/incidents")]);
      const incs = (il.incidents || []).filter((i) => !i.closed);
      const rbs = d.runbooks || {};
      const incTs = (i) => window.LanMapI18n?.formatDateTime?.(i.startedAt) || String(i.startedAt || "").replace("T", " ").slice(0, 16);
      const send = (url, body) => fetchJson(url, { method: "POST", headers: authHeaders(), body: JSON.stringify(body) }).catch((e) => { toast(e.message, "err"); return null; });
      drawCard(card, `
        <div class="settings-card-head" style="margin-bottom:6px">
          <h3>🧾 ${esc(t("v42RunbooksTitle", "Incident Timeline & Runbooks"))}</h3>
          <button type="button" class="btn xs" id="v42-rb-open">📖 ${esc(t("v42RunbooksEdit", "Runbooks"))}</button>
        </div>
        <div class="v24-row" style="margin-bottom:6px">
          <input id="v42-inc-t" type="text" placeholder="${esc(t("v42IncPh", "Log incident (e.g. WAN flap on ONT)"))}" style="flex:1;font-size:11.5px" />
          <button type="button" class="btn xs primary" id="v42-inc-add">＋</button>
        </div>
        ${incs.slice(0, 6).map((i) => `<div style="display:flex;justify-content:space-between;align-items:center;font-size:11.5px;padding:3px 0;border-bottom:1px solid var(--border)">
          <span style="${i.status === "resolved" ? "text-decoration:line-through;opacity:.65" : ""}"><b>${esc(serverText(i.titleKey, i.title, i.titleParams))}</b> <span class="hint">${esc(incTs(i))}</span></span>
          <button type="button" class="btn xs v42-inc-res" data-id="${esc(i.id)}" data-status="${i.status === "resolved" ? "open" : "resolved"}">${i.status === "resolved" ? "↺" : "✓"}</button>
        </div>`).join("") + moreRows(incs.length, 6) || `<div class="hint">${esc(t("v42IncEmpty", "No incidents logged yet."))}</div>`}
      `, fresh);
      card.querySelector("#v42-inc-add")?.addEventListener("click", async () => {
        const title = card.querySelector("#v42-inc-t")?.value?.trim();
        if (!title) return;
        if (await send("/api/v28/incidents", { title })) renderRunbooksCard(true);
      });
      card.querySelectorAll(".v42-inc-res").forEach((b) => b.addEventListener("click", async () => {
        if (await send("/api/v28/incidents", { id: b.dataset.id, status: b.dataset.status })) renderRunbooksCard();
      }));
      card.querySelector("#v42-rb-open")?.addEventListener("click", () => {
        const nodes = [...(window.LanMapApp?.getData?.()?.nodes || [])].sort((a, b) => String(a.label || a.id).localeCompare(String(b.label || b.id)));
        const opts = nodes.map((n) => `<option value="${esc(n.id)}">${esc(n.label || n.id)}</option>`).join("");
        const m = openModal("v42-rb-modal", `📖 ${esc(t("v42RunbooksTitle", "Device Recovery Runbooks"))}`, `
          <div class="v24-row">
            <select id="v42-rb-sel" style="flex:1">${opts}</select>
            <button type="button" class="btn xs primary" id="v42-rb-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
          </div>
          <textarea id="v42-rb-md" rows="10" maxlength="8000" placeholder="${esc(t("v42RbMdPh", "# Recovery Steps\n1. Check power & fiber LED\n2. Run Fiber ONT Auto-Recovery Flow")).replace(/\n/g, "&#10;")}" style="width:100%;font-family:ui-monospace,monospace;font-size:12px;padding:8px"></textarea>
          <div id="v42-rb-msg" class="hint"></div>
        `);
        const sel = m.querySelector("#v42-rb-sel");
        const ta = m.querySelector("#v42-rb-md");
        const loadCur = () => { if (sel && ta) ta.value = rbs[sel.value] || ""; };
        sel?.addEventListener("change", loadCur);
        loadCur();
        m.querySelector("#v42-rb-save")?.addEventListener("click", async () => {
          const nid = sel?.value;
          if (!nid) return;
          const res = await send("/api/v42/runbooks/save", { nodeId: nid, markdown: ta.value });
          if (res) rbs[nid] = ta.value;
          m.querySelector("#v42-rb-msg").textContent = res ? `✓ ${t("v42RbSaved", "Runbook saved.")}` : t("v42RbSaveErr", "Could not save the runbook.");
        });
      });
    } catch (e) { cardError(card, titleHtml, e, renderRunbooksCard); }
  }

  function boot() {
    renderRunbooksCard();
    document.getElementById("tab-audit")?.addEventListener("click", renderRunbooksCard);
    window.addEventListener("lanmap:signed-in", renderRunbooksCard);
    window.addEventListener("lanmap:langchange", renderRunbooksCard);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
