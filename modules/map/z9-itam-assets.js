/* Z9 Control Center — ITAM: the list of all equipment, with who has it, its stage, its warranty and what it is worth today. */
(() => {
  "use strict";

  const { t, esc, ico, press, fetchJson } = window.Z9Core;
  const Kinds = window.Z9CmdbKinds, Forms = window.Z9ItamForms;
  const PER_PAGE = 50, SOON = 60;
  let show = "", words = "", page = 1, sort = { key: "name", dir: 1 };

  const isOut = (a) => ["retired", "disposed"].includes(a.stage);
  const daysTo = (day) => Math.round((Date.parse(day) - Date.parse(new Date().toISOString().slice(0, 10))) / 86400000);
  const isLate = (a) => Boolean(a.holder?.due) && daysTo(a.holder.due) < 0;
  const isOver = (a) => Boolean(a.warrantyEnd) && !isOut(a) && daysTo(a.warrantyEnd) < 0;
  const endsSoon = (a) => Boolean(a.warrantyEnd) && !isOut(a) && !isOver(a) && daysTo(a.warrantyEnd) <= SOON;
  const FILTERS = {
    "": ["box", () => t("epListFltAll", "All"), (a) => !isOut(a)],
    out: ["user", () => t("itamOut", "Handed out"), (a) => !isOut(a) && Boolean(a.holder)],
    stock: ["layers", () => t("cmdbStStock", "In storage"), (a) => a.stage === "stock"],
    late: ["clock", () => t("cpInvOverdue", "Overdue"), (a) => !isOut(a) && isLate(a)],
    warranty: ["shield", () => t("itamWarrantySoon", "Warranty ends soon"), endsSoon],
    gone: ["trash", () => t("itamGone", "Retired and disposed of"), isOut],
  };

  const COLUMNS = () => [["id", "ID"], ["name", t("commonAppsColName", "Name")], ["who", t("itamHolder", "Who has it")], ["place", t("epOverLocation", "Location")], ["stage", t("cmdbStage", "Lifecycle stage")],
    ["serial", t("epOverSerial", "Serial number")], ["purchaseDate", t("assetBought", "Purchase date")], ["warrantyEnd", t("assetWarranty", "Warranty ends")], ["price", t("itamPrice", "Price")], ["value", t("itamValue", "Value today")]];
  const valueOf = (a, key) => (key === "who" ? Forms.who(a.holder) : key === "stage" ? Kinds.STAGES()[a.stage] || "" : a[key] ?? "");
  const inOrder = (a, b) => String(valueOf(a, sort.key)).localeCompare(String(valueOf(b, sort.key)), undefined, { numeric: true, sensitivity: "base" }) * sort.dir;
  const text = (a) => [a.id, a.name, a.vendor, a.model, a.serial, a.place, a.category, a.supplier, a.invoice, a.owner, Forms.who(a.holder), Kinds.of(a.kind)[1], Kinds.STAGES()[a.stage]].join(" ").toLowerCase();
  const day = (x) => esc(window.Z9I18n.formatDate(x) || x || "—");

  function row(a, d) {
    const about = [a.vendor, a.model].filter(Boolean).join(" ");
    return `<tr data-asset="${esc(a.key)}"><td style="white-space:nowrap"><code>${esc(a.id)}</code></td>
      <td style="min-width:170px" data-i18n-skip><button type="button" style="all:unset;cursor:pointer;font-weight:600"><span style="display:inline-flex;gap:6px;align-items:center">${ico(Kinds.of(a.kind)[0], 14)} ${esc(a.name)}</span></button>${about ? `<div class="hint" style="margin:0">${esc(about)}</div>` : ""}</td>
      <td data-i18n-skip>${a.holder ? `${esc(Forms.who(a.holder))}<div class="hint" style="margin:0${isLate(a) ? ";color:var(--red)" : ""}">${a.holder.due ? `${esc(t("itamDue", "Due back"))}: ${day(a.holder.due)}` : day(a.holder.from)}</div>` : "—"}</td>
      <td data-i18n-skip>${esc(a.place || "—")}</td><td>${esc(Kinds.STAGES()[a.stage] || "—")}${a.stageSince ? `<div class="hint" style="margin:0">${day(a.stageSince)}</div>` : ""}</td>
      <td data-i18n-skip>${a.serial ? `<code>${esc(a.serial)}</code>` : "—"}</td><td style="white-space:nowrap">${day(a.purchaseDate)}</td>
      <td style="white-space:nowrap">${endsSoon(a) || isOver(a) ? `<span class="v24-pill ${isOver(a) ? "err" : "warn"}">${day(a.warrantyEnd)}</span>` : day(a.warrantyEnd)}</td>
      <td style="text-align:end;white-space:nowrap">${a.price ? esc(Forms.money(a.price, d)) : "—"}</td><td style="text-align:end;white-space:nowrap">${a.value === null || a.value === undefined ? "—" : esc(Forms.money(a.value, d))}</td></tr>`;
  }

  const openItem = (key) => { document.getElementById("z9-itam-window")?.remove(); window.Z9CmdbLink.go(key); };

  function draw(box, d, again) {
    const q = words.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const rows = d.assets.filter((a) => FILTERS[show][2](a) && q.every((w) => text(a).includes(w))).sort(inOrder);
    const pages = Math.max(1, Math.ceil(rows.length / PER_PAGE));
    page = Math.min(page, pages);
    const sum = (key) => rows.reduce((n, a) => n + (a[key] || 0), 0);
    box.innerHTML = `<div style="display:flex;flex-direction:column;gap:10px">${d.adviseDatabase ? window.Z9DatabaseAdvice.html() : ""}
      <p class="hint" style="margin:0">${esc(t("itamHint", "What you own: what it cost, what it is worth today, who has it, and when the warranty ends. Click one to hand it out, take it back or dispose of it."))}</p>
      <div style="display:flex;gap:6px;flex-wrap:wrap">${Object.entries(FILTERS).map(([id, [icon, name, fits]]) => {
        const n = d.assets.filter(fits).length;
        return n || !id ? `<button type="button" class="btn xs ${show === id ? "primary" : ""}" data-show="${id}" aria-pressed="${show === id}">${ico(icon, 13)} ${esc(name())} <b>${n}</b></button>` : "";
      }).join("")}</div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center"><input type="search" data-find value="${esc(words)}" placeholder="${esc(t("cmdbFind", "Search ID, name, serial number, address or port…"))}" style="flex:1;min-width:200px;max-width:460px" />
        <button type="button" class="btn xs primary z9-edit-itam" data-new>${ico("plus", 13)} ${esc(t("cmdbNew", "New item"))}</button>
        <button type="button" class="btn xs z9-edit-server" data-years>${ico("sliders", 13)} ${esc(t("itamYears", "Years of use"))}: ${d.years}</button>
        <span style="margin-inline-start:auto;font-size:12.5px">${esc(t("itamPrice", "Price"))}: <b>${esc(Forms.money(sum("price"), d))}</b> · ${esc(t("itamValue", "Value today"))}: <b>${esc(Forms.money(sum("value"), d))}</b></span></div>
      ${rows.length ? `<div class="table-card" style="overflow-x:auto;margin:0"><table class="inv-table"><thead><tr>${COLUMNS().map(([key, label]) => `<th aria-sort="${key !== sort.key ? "none" : sort.dir > 0 ? "ascending" : "descending"}"><button type="button" data-sort="${key}" style="all:unset;cursor:pointer;white-space:nowrap">${esc(label)}${key === sort.key ? (sort.dir > 0 ? " ▲" : " ▼") : ""}</button></th>`).join("")}</tr></thead>
        <tbody>${rows.slice((page - 1) * PER_PAGE, page * PER_PAGE).map((a) => row(a, d)).join("")}</tbody></table></div>` : `<div class="hint">${esc(t("navNothing", "Nothing found."))}</div>`}
      ${pages > 1 ? `<div style="display:flex;gap:8px;align-items:center;justify-content:flex-end"><button type="button" class="btn xs" data-page="-1" ${page === 1 ? "disabled" : ""} aria-label="◀">◀</button>
        <span class="hint" style="margin:0">${esc(t("slogHistPage", "Page {p} of {n}", { p: page, n: pages }))}</span><button type="button" class="btn xs" data-page="1" ${page === pages ? "disabled" : ""} aria-label="▶">▶</button></div>` : ""}</div>`;
    const redraw = () => draw(box, d, again);
    const on = (sel, run) => box.querySelectorAll(sel).forEach((el) => el.addEventListener("click", () => run(el)));
    window.Z9DatabaseAdvice.bind(box);
    on("[data-show]", (b) => { show = b.dataset.show; page = 1; redraw(); });
    on("[data-sort]", (b) => { const key = b.dataset.sort; sort = { key, dir: key === sort.key ? -sort.dir : 1 }; redraw(); });
    on("[data-page]", (b) => { page += Number(b.dataset.page); redraw(); });
    on("tr[data-asset]", (tr) => { if (!String(getSelection())) openItem(tr.dataset.asset); });
    press(box.querySelector("[data-new]"), () => window.Z9CmdbForms.item({ kind: "monitor" }, openItem));
    box.querySelector("[data-years]").addEventListener("click", () => Forms.years(d.years, again));
    box.querySelector("[data-find]").addEventListener("input", (e) => {
      const caret = e.target.selectionStart;
      words = e.target.value; page = 1;
      redraw();
      const field = box.querySelector("[data-find]");
      field.focus();
      field.setSelectionRange(caret, caret);
    });
  }

  async function render(box, again) {
    const d = await fetchJson("/api/itam/assets");
    Kinds.setTypes(d.types);
    draw(box, d, again);
  }

  window.Z9ItamAssets = { render, openItem };
})();
