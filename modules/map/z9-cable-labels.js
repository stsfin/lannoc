/* Z9 Control Center — Printable labels for the confirmed cables of the map. */
(() => {
  "use strict";

  const { t, esc, trMsg, qrSvg } = window.Z9Core;
  const byId = (id) => document.getElementById(id);

  const labelHtml = (x) => `<div style="border:1px dashed var(--border);border-radius:6px;padding:8px 10px;background:var(--surface);font-family:ui-monospace,Consolas,monospace;font-size:11px;display:flex;gap:8px;align-items:center;break-inside:avoid">
      <div style="flex-shrink:0;line-height:0;background:#fff">${qrSvg(x.qr, 72)}</div>
      <div style="min-width:0;overflow-wrap:anywhere">
        <div style="color:var(--muted);font-size:10px">${esc(x.id)}</div>
        <div style="font-weight:700;color:var(--text)">${esc(x.from)}</div>
        <div style="color:var(--accent);font-size:10px;margin:2px 0">↕ ${esc((x.kind !== "wifi" && x.kind) || t("ui.linkWord", "Link"))}</div>
        <div style="font-weight:700;color:var(--text)">${esc(x.to)}</div>
      </div>
    </div>`;

  byId("btn-print-labels")?.addEventListener("click", async () => {
    const grid = byId("labels-grid"), note = (text) => { grid.innerHTML = `<div class="hint">${esc(text)}</div>`; };
    note(t("commonLoading", "Loading…"));
    byId("labels-modal").classList.add("open");
    try {
      const cables = (await window.Z9CableList.map()).filter((x) => x.confirmed);
      if (cables.length) grid.innerHTML = cables.map(labelHtml).join("");
      else note(t("ui.noConfirmedLinksPrint", "No confirmed links to print."));
    } catch (e) { note(`⚠️ ${trMsg(e.message)}`); }
  });
  byId("btn-close-labels")?.addEventListener("click", () => byId("labels-modal")?.classList.remove("open"));
  byId("btn-do-print-labels")?.addEventListener("click", () => window.print());

  window.addEventListener("keydown", (e) => { if (e.key === "Escape") byId("labels-modal")?.classList.remove("open"); });
})();
