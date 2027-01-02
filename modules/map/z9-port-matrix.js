/* Z9 Control Center — The table of all cables with their ports on the Rack page, and its QR labels. */
(() => {
  "use strict";

  const { t, esc, fetchJson, toast } = window.Z9Core;

  let _matrixRows = [];
  let _matrixErr = "";
  let _matrixPage = 1;
  let _matrixFilter = "";

  function renderPortMatrixCard() {
    const rackView = document.getElementById("rack-view");
    if (!rackView) return;
    let card = document.getElementById("v39-port-matrix-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v39-port-matrix-card";
      card.className = "v24-card";
      rackView.appendChild(card);
    }
    const q = _matrixFilter.toLowerCase();
    const filtered = q
      ? _matrixRows.filter((r) => `${r.cableId} ${r.srcName} ${r.srcPort} ${r.dstName} ${r.dstPort} ${r.dstIp} ${r.vlan} ${r.wallJack} ${r.room} ${r.patchPanel} ${r.patchPort}`.toLowerCase().includes(q))
      : _matrixRows;
    const pageSize = 10;
    const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
    if (_matrixPage > totalPages) _matrixPage = totalPages;
    if (_matrixPage < 1) _matrixPage = 1;
    const slice = filtered.slice((_matrixPage - 1) * pageSize, _matrixPage * pageSize);
    const tbody = slice.map((r) => `
      <tr>
        <td><button type="button" class="btn xs" data-cmdb-item="cable:${esc(r.linkId || r.bookId)}"><code>${esc(r.cableId)}</code></button></td>
        <td><b>${esc(r.srcName)}</b> <span class="hint">${esc(r.srcPort)}</span></td>
        <td>${r.online === false ? "🔴" : r.online ? "🟢" : "⚪"} <b>${esc(r.dstName)}</b> <span class="hint">${esc(r.dstPort)}</span></td>
        <td><code>${esc(r.dstIp || "—")}</code></td>
        <td>${esc(r.vlan || r.type)}</td>
      </tr>
    `).join("");
    card.innerHTML = `
      <div class="v24-head">
        <h3>🔌 ${esc(t("portMatrixTitle", "Patch-Panel & QR Cable Label Matrix"))}</h3>
        <div class="v24-row" style="margin:0">
          <input id="v39-mx-q" type="text" placeholder="${esc(t("changeFeedFilterPh", "Filter…"))}" value="${esc(_matrixFilter)}" style="width:140px" />
          <button type="button" class="btn xs primary" id="v39-mx-print">🖨 ${esc(t("portMatrixPrintBtn", "Print QR Cable Labels"))}</button>
        </div>
      </div>
      ${tbody ? `<table class="v24-table"><thead><tr><th>ID</th><th>${esc(t("portMatrixColSrcPort", "Source / Port"))}</th><th>${esc(t("portMatrixColDevPort", "Device / Port"))}</th><th>IP</th><th>${esc(t("portMatrixColVlanType", "VLAN / Type"))}</th></tr></thead><tbody>${tbody}</tbody></table>` : _matrixErr ? "" : `<div class="hint">—</div>`}
      ${_matrixErr ? `<div class="hint">${esc(_matrixErr)}</div>` : ""}
      ${filtered.length > pageSize ? `<div style="display:flex;align-items:center;gap:6px;margin-top:8px;font-size:11.5px">
        <button type="button" class="btn xs" id="v39-mx-prev" ${_matrixPage <= 1 ? "disabled" : ""}>◀</button>
        <span class="hint">${esc(t("commonSvcPage", "Page"))} ${_matrixPage} / ${totalPages} (${filtered.length})</span>
        <button type="button" class="btn xs" id="v39-mx-next" ${_matrixPage >= totalPages ? "disabled" : ""}>▶</button>
      </div>` : ""}
    `;
    card.querySelector("#v39-mx-q")?.addEventListener("input", (ev) => {
      const at = ev.target.selectionStart;
      _matrixFilter = ev.target.value;
      _matrixPage = 1;
      renderPortMatrixCard();
      const field = card.querySelector("#v39-mx-q");  // a new one: the card was drawn again
      field.focus();
      field.setSelectionRange(at, at);
    });
    card.querySelector("#v39-mx-prev")?.addEventListener("click", () => { _matrixPage = Math.max(1, _matrixPage - 1); renderPortMatrixCard(); });
    card.querySelector("#v39-mx-next")?.addEventListener("click", () => { _matrixPage = Math.min(totalPages, _matrixPage + 1); renderPortMatrixCard(); });
    card.querySelector("#v39-mx-print")?.addEventListener("click", async () => {
      const w = window.open("", "_blank");
      if (!w) return toast(t("popupBlocked", "The browser blocked the new window. Allow pop-ups for this page and try again."), "warn");
      const base = window.location.origin;
      // the labels promised QR codes but printed text only
      let qrById = {};
      try {
        const qj = await fetchJson(`/api/v39/port-matrix?qr=1&base=${encodeURIComponent(base)}`);
        (qj.rows || []).forEach((r) => { if (r.qr) qrById[r.cableId] = r.qr; });
      } catch (e) { toast(e.message, "err"); }  // the labels come without QR codes
      const labels = filtered.map((r) => `
        <div class="lbl">${qrById[r.cableId] ? `<div style="float:right;margin-inline-start:6px">${qrById[r.cableId]}</div>` : ""}
          <div class="id">${esc(r.cableId)} · ${esc(r.vlan || r.type)}</div>
          <div class="line"><b>${esc(r.srcName)}</b> (${esc(r.srcPort)}) → <b>${esc(r.dstName)}</b></div>
          <div class="sub">${esc(r.dstIp || "")} · ${esc(base + r.open)}</div>
        </div>
      `).join("");
      w.document.write(`<!doctype html><html><head><meta charset="utf-8"><title>${esc(t("portMatrixTitle", "Patch-Panel & QR Cable Label Matrix"))}</title>
        <style>body{font-family:system-ui,sans-serif;margin:16px}.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}.lbl{border:1px dashed #334155;border-radius:6px;padding:8px;font-size:11px}.id{font-weight:800;color:#0284c7;margin-bottom:3px}.sub{color:#64748b;font-size:9.5px;margin-top:3px;word-break:break-all}@media print{.np{display:none}}</style>
        </head><body><div class="np" style="margin-bottom:10px"><button onclick="window.print()">🖨 ${esc(t("portMatrixPrintBtn", "Print QR Cable Labels"))}</button></div><div class="grid">${labels}</div></body></html>`);
      w.document.close();
    });
  }

  async function refreshPortMatrix() {
    try {
      const r = await fetchJson("/api/v39/port-matrix");
      _matrixRows = r.rows || [];
      _matrixErr = "";
    } catch (e) { _matrixErr = "❌ " + e.message; }
    renderPortMatrixCard();
  }

  function boot() {
    refreshPortMatrix();
    document.getElementById("tab-rack")?.addEventListener("click", refreshPortMatrix);
    window.addEventListener("z9:langchange", renderPortMatrixCard);
  }

  boot();
})();
