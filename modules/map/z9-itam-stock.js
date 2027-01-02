/* Z9 Control Center — ITAM: what is in stock. Things that are only counted, and the equipment in storage by model. */
(() => {
  "use strict";

  const { t, esc, ico, press, fetchJson, postJson, askDelete } = window.Z9Core;
  const Kinds = window.Z9CmdbKinds, Forms = window.Z9ItamForms, Store = window.Z9RmmStore;
  const day = (x) => window.Z9I18n.formatDate(x) || x || "";

  async function article(x, done) {
    await Forms.customers();
    const { input, number, pair } = Forms, { form, field } = window.Z9CmdbForms;
    form(x.id ? x.name : t("itamStockNew", "New stock item"), "layers", `${input("name", t("commonAppsColName", "Name"), x.name)}
      ${pair(input("place", t("epOverLocation", "Location"), x.place), field(t("commonCustomer", "Customer"), `<select data-f="customerId">${Store.custOptions(x.customerId || "")}</select>`))}
      ${pair(x.id ? "" : number("count", t("cmdbStStock", "In storage"), "", 'min="0" step="1"'), number("min", t("itamMin", "Minimum"), x.min || "", 'min="0" step="1"'), number("price", `${t("itamPrice", "Price")} (${window.Z9Currency.code})`, x.price || ""))}`,
      async (bd) => { await postJson("/api/itam/stock/save", { id: x.id || "", ...Forms.typed(bd) }); await done(); });
  }

  // sign: 1 to put in, -1 to take out
  async function book(x, sign, done) {
    const suggestions = await Forms.people();
    window.Z9CmdbForms.form(`${sign > 0 ? t("itamPut", "Put in") : t("itamTake", "Take out")}: ${x.name}`, sign > 0 ? "plus" : "minus", `
      ${Forms.pair(Forms.number("n", t("itamPieces", "Pieces"), 1, `min="1" step="1" ${sign < 0 ? `max="${x.count}"` : ""}`), Forms.date("at", t("ispUptimeColDate", "Date"), Forms.today()))}
      ${Forms.input("who", t("itamForWhom", "For whom, or where from"), "", 'type="text" maxlength="160" list="itam-people" autocomplete="off"')}${suggestions}`,
      async (bd) => { const { n, ...more } = Forms.typed(bd); await postJson("/api/itam/stock/book", { id: x.id, change: sign * Math.abs(Number(n)), ...more }); await done(); });
  }

  const log = (x) => window.Z9UI.openModal({
    title: x.name, icon: "clock", maxWidth: "560px",
    bodyHtml: `<table class="v24-table"><tbody data-i18n-skip>${x.log.slice().reverse().map((e) => `<tr><td style="white-space:nowrap">${esc(day(e.at))}</td><td style="text-align:end"><b>${e.change > 0 ? "+" : ""}${e.change}</b></td><td>${esc(e.who)}</td><td class="hint">${esc(e.by)}</td></tr>`).join("")}</tbody></table>`,
  });

  async function render(box, again) {
    const d = await fetchJson("/api/itam/stock");
    Kinds.setTypes(d.types);
    await Forms.customers();
    const customer = (id) => Store.S.customers.find((c) => c.id === id)?.name || "";
    const rows = d.stock.slice().sort((a, b) => a.name.localeCompare(b.name));
    const icon = (what, x, sign, word, more = "") => `<button type="button" class="btn xs ${more}" data-do="${what}" data-id="${esc(x.id)}" title="${esc(word)}" aria-label="${esc(`${word}: ${x.name}`)}">${ico(sign, 12)}</button>`;
    box.innerHTML = `<div style="display:flex;flex-direction:column;gap:12px"><p class="hint" style="margin:0">${esc(t("itamStockHint", "Things that are only counted, such as patch cords or mice. Below them is the equipment with an entry of its own that is in storage."))}</p>
      <button type="button" class="btn xs primary z9-edit-itam" data-new style="align-self:flex-start">${ico("plus", 13)} ${esc(t("itamStockNew", "New stock item"))}</button>
      ${rows.length ? `<div class="table-card" style="overflow-x:auto;margin:0"><table class="inv-table"><thead><tr>${[t("commonAppsColName", "Name"), t("epOverLocation", "Location"), t("commonCustomer", "Customer"), t("cmdbStStock", "In storage"), t("itamMin", "Minimum"), t("itamPrice", "Price"), ""].map((x) => `<th>${esc(x)}</th>`).join("")}</tr></thead>
        <tbody>${rows.map((x) => `<tr><td data-i18n-skip><b>${esc(x.name)}</b></td><td data-i18n-skip>${esc(x.place || "—")}</td><td data-i18n-skip>${esc(customer(x.customerId) || "—")}</td>
          <td><span class="v24-pill ${x.count < x.min ? "err" : "ok"}">${x.count}</span></td><td>${x.min || "—"}</td><td style="white-space:nowrap">${x.price ? esc(Forms.money(x.price, d)) : "—"}</td>
          <td style="white-space:nowrap;text-align:end">${icon("take", x, "minus", t("itamTake", "Take out"), "z9-edit-itam")} ${icon("put", x, "plus", t("itamPut", "Put in"), "z9-edit-itam")} ${icon("log", x, "clock", t("cmdbHistory", "History"))} ${icon("edit", x, "edit", t("commonRoleEdit", "Edit"), "z9-edit-itam")} ${icon("del", x, "trash", t("deleteBtn", "Delete"), "danger z9-edit-itam")}</td></tr>`).join("")}</tbody></table></div>` : `<div class="hint">${esc(t("cmdbEmpty", "Nothing written yet."))}</div>`}
      <h3 style="margin:6px 0 0;font-size:14px">${esc(t("itamShelf", "Equipment in storage"))}</h3>
      ${d.shelf.length ? `<table class="v24-table"><tbody>${d.shelf.map((s) => `<tr><td style="width:22px">${ico(Kinds.of(s.kind)[0], 14)}</td><td data-i18n-skip><b>${esc(s.model)}</b></td><td style="width:1%"><span class="v24-pill ok">${s.items.length}</span></td>
        <td data-i18n-skip><span style="display:flex;gap:4px;flex-wrap:wrap">${s.items.slice(0, 20).map((i) => `<button type="button" class="btn xs" data-open="${esc(i.key)}">${esc(i.name)}</button>`).join("")}${s.items.length > 20 ? `<span class="hint" style="margin:0">${esc(t("listMore", "+{n} more", { n: s.items.length - 20 }))}</span>` : ""}</span></td></tr>`).join("")}</tbody></table>` : `<div class="hint">${esc(t("navNothing", "Nothing found."))}</div>`}</div>`;
    const run = {
      take: (x) => book(x, -1, again), put: (x) => book(x, 1, again), log, edit: (x) => article(x, again),
      del: async (x) => { if (await askDelete(x.name)) { await postJson("/api/itam/stock/delete", { id: x.id }); await again(); } },
    };
    press(box.querySelector("[data-new]"), () => article({}, again));
    box.querySelectorAll("[data-do]").forEach((b) => press(b, () => run[b.dataset.do](rows.find((x) => x.id === b.dataset.id))));
    box.querySelectorAll("[data-open]").forEach((b) => b.addEventListener("click", () => window.Z9ItamAssets.openItem(b.dataset.open)));
  }

  window.Z9ItamStock = { render };
})();
