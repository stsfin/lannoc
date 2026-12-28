/* Z9 Control Center — The window that matches a pasted list against the devices on the map. */
(() => {
  "use strict";

  const { t, esc, ico, authHeaders, postJson, serverText } = window.Z9Core;

  function openFuzzyImportModal() {
    document.getElementById("v51-fuzzy-modal")?.remove();
    const bd = document.createElement("div");
    bd.id = "v51-fuzzy-modal";
    bd.style.cssText = "position:fixed;inset:0;z-index:9980;background:rgba(5,10,20,.82);display:flex;align-items:center;justify-content:center;padding:16px";
    bd.innerHTML = `
      <div class="modal-card" style="width:min(820px,95vw);max-height:88vh;display:flex;flex-direction:column">
        <div class="modal-head">
          <h3>${ico("shuffle", 16)} ${esc(t("toolsFuzzyTitle", "Match a List Against the Map"))}</h3>
          <button type="button" class="btn xs" id="v51-fz-x">✕</button>
        </div>
        <div style="padding:14px;overflow:auto;display:flex;flex-direction:column;gap:8px">
          <div class="hint" style="font-size:11.5px">${esc(t("toolsFuzzyHint", "Paste rows as CSV or JSON, for example from IT Glue, NetBox, Snipe-IT or a spreadsheet. Z9 finds out what each column holds and which device on the map each row is. Nothing is changed."))}</div>
          <textarea id="v51-fz-in" rows="5" placeholder="Host,IPAddr,SerialNo&#10;Core-SW1,192.0.2.2,SN12345" style="width:100%;box-sizing:border-box;font-family:monospace;font-size:11.5px"></textarea>
          <button type="button" class="btn xs primary" id="v51-fz-run" style="align-self:flex-start">${esc(t("importMatchFuzzyRun", "Map & Match Devices"))}</button>
          <div id="v51-fz-out" style="font-size:11.5px"></div>
        </div>
      </div>
    `;
    document.body.appendChild(bd);
    bd.querySelector("#v51-fz-x")?.addEventListener("click", () => bd.remove());
    bd.addEventListener("click", (e) => { if (e.target === bd) bd.remove(); });
    bd.querySelector("#v51-fz-run")?.addEventListener("click", async () => {
      const out = bd.querySelector("#v51-fz-out");
      out.textContent = t("loadingWord", "Loading...");
      try {
        const r = await postJson("/api/v51/ai/fuzzy-match", { rawText: bd.querySelector("#v51-fz-in").value }, authHeaders());
        const kinds = { mac: "MAC", ip: "IP", serial: t("epOverSerial", "Serial number"), vendor: t("epOverManufacturer", "Manufacturer"), room: t("roomWord", "Room"), name: t("colName", "Name") };
        const by = { mac: "MAC", ip: "IP", name: t("fzByName", "similar name") };
        const cmap = Object.entries(r.columnMap || {}).map(([k, v]) => `<code>${esc(k)}</code> → <b>${esc(kinds[v] || v)}</b>`).join(" · ");
        const rows = (r.matches || []).map((m) => `
          <div style="display:flex;justify-content:space-between;gap:8px;padding:5px 0;border-bottom:1px solid var(--border)">
            <span><b>${esc(m.imported.name || m.imported.ip || m.imported.mac || "—")}</b> <span class="hint">${esc(m.imported.name ? m.imported.ip || "" : "")}</span></span>
            <span>${m.matchedNodeId ? `→ <b>${esc(m.matchedLabel)}</b> <span class="badge" style="color:var(--green)">${m.confidencePct}%</span>` : `<span class="badge">${esc(t("fzNotOnMap", "Not on the map"))}</span>`} <span class="hint">${esc(by[m.matchedBy] || "")}</span></span>
          </div>
        `).join("");
        const more = r.total > r.rowCount ? `<div class="hint">${esc(serverText("shownOf", "{n} of {total} shown", { n: r.rowCount, total: r.total }))}</div>` : "";
        out.innerHTML = `<div style="margin-bottom:6px">${cmap || esc(t("fzErrRows", "Z9 could not read the rows. Paste CSV with a header row, or a JSON list of objects."))}</div>${rows}${more}`;
      } catch (e) { out.textContent = `✕ ${e.message}`; }
    });
  }

  window.Z9ImportMatch = { open: openFuzzyImportModal };
})();
