/* Z9 Control Center — The cable book (Tools, QR & Cable Print Studio): every cable of the map and those that are only written down, with wall jacks and patch panels. */
(() => {
  "use strict";

  const { t, esc, ico, postJson, loadCard, askDelete, press } = window.Z9Core;
  const PER_PAGE = 15;
  let words = "", page = 1;
  const port = (v) => (!v || v === "—" ? "" : v);

  async function mountCableBookCard() {
    const grid = document.getElementById("v47-studio-cable-book-host");
    if (!grid) return;
    let card = document.getElementById("v45-cable-book-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.style.margin = "0";
      card.id = "v45-cable-book-card";
      grid.appendChild(card);
    }
    const data = await loadCard(card, "/api/v39/port-matrix", { rows: [] });
    if (data) draw(card, data.rows);
  }

  function draw(card, all) {
    const end = (name, p) => `<b data-i18n-skip>${esc(name || "—")}</b> <span class="hint">${esc(port(p))}</span>`;
    const rows = all.filter((r) => Object.values(r).join(" ").toLowerCase().includes(words.trim().toLowerCase()));
    const pages = Math.max(1, Math.ceil(rows.length / PER_PAGE));
    page = Math.min(page, pages);
    const shown = rows.slice((page - 1) * PER_PAGE, page * PER_PAGE);
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🔌 ${esc(t("cableTitle", "Patch-Panel & Wall-Jack Cable Book"))}</h3>
        <span style="display:inline-flex;gap:6px;flex-wrap:wrap"><button type="button" class="btn xs primary" data-new-cable>${ico("plus", 12)} ${esc(t("cableAdd", "New cable"))}</button>
        <a href="/api/v45/cable-book/labels?lang=${encodeURIComponent(window.Z9I18n?.getLang?.() || "en")}" target="_blank" class="btn xs" style="text-decoration:none">🖨️ ${esc(t("printLabelsBtn", "Print Labels"))}</a></span>
      </div>
      <p class="hint" style="margin:0">${esc(t("cableBookHint", "The cables of the map, and those that you write down here. Wall jack, patch panel and room can be added to both."))}</p>
      <input type="search" data-find-cable value="${esc(words)}" placeholder="${esc(t("changeFeedFilterPh", "Filter…"))}" style="max-width:260px" />
      ${shown.length ? `<div style="overflow-x:auto"><table class="v24-table">
        <thead><tr><th>${esc(t("cableIdLbl", "Cable ID"))}</th><th>${esc(t("portMatrixColSrcPort", "Source / Port"))}</th><th>${esc(t("portMatrixColDevPort", "Device / Port"))}</th><th>${esc(t("cableWallJackLbl", "Wall Jack"))}</th><th>${esc(t("cablePatchPanelLbl", "Patch Panel"))}</th><th></th></tr></thead>
        <tbody>${shown.map((r, i) => `<tr><td><button type="button" class="btn xs" data-cmdb-item="cable:${esc(r.linkId || r.bookId)}"><code>${esc(r.cableId)}</code></button></td>
          <td>${end(r.srcName, r.srcPort)}</td><td>${end(r.dstName, r.dstPort)}</td><td data-i18n-skip>${esc(r.wallJack)} <span class="hint">${esc(r.room)}</span></td>
          <td data-i18n-skip>${r.patchPort ? esc(`${r.patchPanel} / ${r.patchPort}`) : ""} ${r.cableType ? `<span class="badge">${esc(r.cableType)}</span>` : ""}</td>
          <td style="text-align:end;white-space:nowrap"><button type="button" class="btn xs" data-edit-cable="${i}" aria-label="${esc(t("commonRoleEdit", "Edit"))}" title="${esc(t("commonRoleEdit", "Edit"))}">${ico("edit", 12)}</button>
            ${r.bookId ? `<button type="button" class="btn xs danger" data-del-cable="${i}" aria-label="${esc(t("deleteBtn", "Delete"))}" title="${esc(r.linkId ? t("cableForget", "Delete what is written down. The cable stays on the map.") : t("deleteBtn", "Delete"))}">${ico("trash", 12)}</button>` : ""}</td></tr>`).join("")}</tbody></table></div>`
      : `<div class="hint">${esc(all.length ? t("navNothing", "Nothing found.") : t("cableEmpty", "No physical cable traces recorded yet."))}</div>`}
      ${pages > 1 ? `<div style="display:flex;gap:8px;align-items:center"><button type="button" class="btn xs" data-cable-page="-1" ${page === 1 ? "disabled" : ""} aria-label="◀">◀</button>
        <span class="hint" style="margin:0">${esc(t("slogHistPage", "Page {p} of {n}", { p: page, n: pages }))}</span><button type="button" class="btn xs" data-cable-page="1" ${page === pages ? "disabled" : ""} aria-label="▶">▶</button></div>` : ""}`;

    card.querySelector("[data-new-cable]").addEventListener("click", () => window.Z9CableForm.open(null, all, mountCableBookCard));
    card.querySelectorAll("[data-edit-cable]").forEach((b) => b.addEventListener("click", () => window.Z9CableForm.open(shown[b.dataset.editCable], all, mountCableBookCard)));
    card.querySelectorAll("[data-del-cable]").forEach((b) => press(b, async () => {
      const r = shown[b.dataset.delCable];
      if (!(await askDelete(r.wallJack || (r.patchPort && `${r.patchPanel} / ${r.patchPort}`) || r.cableId))) return;
      await postJson("/api/v45/cable-book/delete", { id: r.bookId });
      await mountCableBookCard();
    }));
    card.querySelectorAll("[data-cable-page]").forEach((b) => b.addEventListener("click", () => { page += Number(b.dataset.cablePage); draw(card, all); }));
    card.querySelector("[data-find-cable]").addEventListener("input", (e) => {
      const at = e.target.selectionStart;
      words = e.target.value; page = 1;
      draw(card, all);
      const field = card.querySelector("[data-find-cable]");
      field.focus();
      field.setSelectionRange(at, at);
    });
  }

  window.Z9CableBook = { mount: mountCableBookCard };

  function boot() {
    mountCableBookCard();
    document.getElementById("tab-tools")?.addEventListener("click", () => setTimeout(mountCableBookCard, 120));
    window.addEventListener("z9:signed-in", mountCableBookCard);
    window.addEventListener("z9:langchange", mountCableBookCard);
  }

  boot();
})();
