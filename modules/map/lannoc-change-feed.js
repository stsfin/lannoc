/* Z9 Control Center — The card Network Change Feed on the Audit page. */
(() => {
  "use strict";

  const { t, esc, fetchJson } = window.LanMapCore;

  let _changesData = null;
  let _changesErr = "";
  let _changesPage = 1;
  let _changesShowAll = false;
  let _changesQuery = "";

  function renderChangesCard() {
    const grid = document.getElementById("audit-grid") || document.getElementById("stats-grid");
    if (!grid) return;
    let card = document.getElementById("v38-changes-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v38-changes-card";
      card.className = "stats-chart-card";
      grid.appendChild(card);
    }
    const all = (_changesData?.events || []);
    const pageSize = 10;
    const totalPages = Math.max(1, Math.ceil(all.length / pageSize));
    if (_changesPage > totalPages) _changesPage = totalPages;
    if (_changesPage < 1) _changesPage = 1;
    const slice = _changesShowAll ? all : all.slice((_changesPage - 1) * pageSize, _changesPage * pageSize);
    const rows = slice.map((e) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:3px 0;border-bottom:1px solid var(--border);font-size:11.5px">
        <span style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">
          <span class="badge" style="font-size:10px">${esc(e.kind)}</span>
          ${e.label ? `<b>${esc(e.label)}</b> · ` : ""}${esc(e.message)}
        </span>
        <span class="hint" style="flex-shrink:0">${esc(e.ts)}</span>
      </div>
    `).join("");
    const pager = all.length > pageSize
      ? `<div style="display:flex;align-items:center;justify-content:space-between;gap:6px;margin-top:8px;padding-top:6px;border-top:1px solid var(--border);font-size:11.5px">
          <div style="display:flex;align-items:center;gap:6px">
            ${_changesShowAll ? "" : `<button type="button" class="btn xs" id="v38-ch-prev" ${_changesPage <= 1 ? "disabled" : ""}>◀</button>
            <span class="hint">${esc(t("v27SvcPage", "Page"))} ${_changesPage} / ${totalPages} (${all.length})</span>
            <button type="button" class="btn xs" id="v38-ch-next" ${_changesPage >= totalPages ? "disabled" : ""}>▶</button>`}
          </div>
          <button type="button" class="btn xs" id="v38-ch-all">${esc(_changesShowAll ? t("v27SvcPaginate", "10 / page") : `${t("v27SvcShowAll", "Show All")} (${all.length})`)}</button>
        </div>`
      : "";
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>📜 ${esc(t("v38ChangesTitle", "Network Change Feed (30d)"))}</h3>
        <div style="display:flex;gap:6px;align-items:center">
          <input id="v38-ch-q" type="text" placeholder="${esc(t("v38ChangesFilterPh", "Filter…"))}" value="${esc(_changesQuery)}" style="width:120px" />
          <button type="button" class="btn xs" id="v38-ch-ref">🔄</button>
        </div>
      </div>
      ${_changesErr ? `<div class="hint">${esc(_changesErr)}</div>` : rows || `<div class="hint">${esc(t("v38NoChanges", "No network changes recorded in the last 30 days."))}</div>`}
      ${pager}
    `;
    card.querySelector("#v38-ch-ref")?.addEventListener("click", () => {
      _changesQuery = card.querySelector("#v38-ch-q")?.value?.trim() || "";
      refreshChanges();
    });
    card.querySelector("#v38-ch-q")?.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter") {
        _changesQuery = ev.target.value.trim();
        refreshChanges();
      }
    });
    card.querySelector("#v38-ch-prev")?.addEventListener("click", () => { _changesPage = Math.max(1, _changesPage - 1); renderChangesCard(); });
    card.querySelector("#v38-ch-next")?.addEventListener("click", () => { _changesPage = Math.min(totalPages, _changesPage + 1); renderChangesCard(); });
    card.querySelector("#v38-ch-all")?.addEventListener("click", () => { _changesShowAll = !_changesShowAll; renderChangesCard(); });
  }

  async function refreshChanges() {
    try {
      _changesData = await fetchJson(`/api/v38/changes?days=30&q=${encodeURIComponent(_changesQuery)}`);
      _changesErr = "";
    } catch (e) { _changesErr = "❌ " + e.message; }
    renderChangesCard();
  }

  function boot() {
    refreshChanges();
    document.getElementById("tab-stats")?.addEventListener("click", refreshChanges);
    window.addEventListener("lanmap:signed-in", refreshChanges);
    window.addEventListener("lanmap:langchange", () => { if (_changesData) renderChangesCard(); });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
