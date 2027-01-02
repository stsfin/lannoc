/* Z9 Control Center — ITAM: the windows to write down a purchase, to hand something out, take it back or dispose of it. */
(() => {
  "use strict";

  const { t, esc, postJson } = window.Z9Core;
  const { form, field, options, suggest } = window.Z9CmdbForms;
  const Store = window.Z9RmmStore;

  const today = () => { const d = new Date(); return new Date(d - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10); };
  const who = (loan) => (loan ? [loan.person, loan.customer, loan.site].filter(Boolean).join(" · ") : "");
  // d: what the server sent along: {currency}
  const money = (n, d) => new Intl.NumberFormat(window.Z9I18n.getLang(), { style: "currency", currency: d.currency || window.Z9Currency.code, maximumFractionDigits: Number.isInteger(n) ? 0 : 2 }).format(n);
  const input = (name, label, value = "", attrs = 'type="text" maxlength="120"') => field(label, `<input data-f="${name}" ${attrs} value="${esc(value)}" />`);
  const date = (name, label, value) => input(name, label, value, 'type="date"');
  const number = (name, label, value, attrs = 'min="0" step="any"') => input(name, label, value, `type="number" inputmode="decimal" ${attrs}`);
  const pair = (...fields) => `<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px">${fields.join("")}</div>`;
  const typed = (bd) => Object.fromEntries([...bd.querySelectorAll("[data-f]")].map((el) => [el.dataset.f, el.value]));
  const customers = async () => { if (!Store.S.customers.length) await Store.refreshRmmCoreCache().catch(() => {}); };
  const people = async () => suggest("itam-people", (await window.Z9People.load()).filter((p) => p.active).map((p) => window.Z9People.shownName(p, p.username)));
  const person = (label) => input("person", label, "", 'type="text" maxlength="120" list="itam-people" autocomplete="off"');

  // a: the asset as the server sends it with an item
  const purchase = (a, done) => form(t("itamCard", "Purchase and handover"), "briefcase", `
    ${a.key.startsWith("device:") || a.hardware || a.key.startsWith("item:") ? pair(input("vendor", t("mobDevVendor", "Vendor"), a.vendor), input("model", t("epOverModel", "Model"), a.model)) : ""}
    ${input("serial", t("epOverSerial", "Serial number"), a.serial, 'type="text" maxlength="64"')}
    ${pair(number("price", `${t("itamPrice", "Price")} (${a.currency})`, a.price || ""), number("years", t("itamYears", "Years of use"), a.ownYears || "", `min="0" max="50" step="any" placeholder="${esc(a.yearsOfUse)}"`))}
    ${pair(date("purchaseDate", t("assetBought", "Purchase date"), a.purchaseDate), date("warrantyEnd", t("assetWarranty", "Warranty ends"), a.warrantyEnd))}
    ${pair(input("supplier", t("itamSupplier", "Supplier"), a.supplier), input("invoice", t("itamInvoice", "Invoice number"), a.invoice, 'type="text" maxlength="80"'))}`,
    async (bd) => { await postJson("/api/itam/purchase", { key: a.key, ...typed(bd) }); await done(); });

  async function handOut(a, done) {
    await customers();
    form(`${t("itamHandOut", "Hand out")}: ${a.name}`, "user", `${person(t("itamPerson", "Person"))}${await people()}
      ${pair(field(t("commonCustomer", "Customer"), `<select data-f="customerId">${Store.custOptions(a.customerId || "")}</select>`), input("site", t("epOverLocation", "Location"), ""))}
      ${pair(date("from", t("itamSince", "Since"), today()), date("due", t("itamDue", "Due back"), ""))}
      ${input("note", t("commonProbeNotes", "Notes"), "", 'type="text" maxlength="300"')}`,
    async (bd) => { await postJson("/api/itam/hand-out", { key: a.key, ...typed(bd) }); await done(); });
  }

  const stages = (ids, now) => options(Object.fromEntries(ids.map((id) => [id, window.Z9CmdbKinds.STAGES()[id]])), now);
  const takeBack = (a, done) => form(`${t("itamTakeBack", "Take back")}: ${a.name}`, "arrowLeft", `<div data-i18n-skip>${esc(who(a.holder))}</div>
    ${pair(date("at", t("itamBack", "Returned"), today()), field(t("cmdbStage", "Lifecycle stage"), `<select data-f="stage">${stages(["stock", "repair", "retired"], "stock")}</select>`))}
    ${input("note", t("commonProbeNotes", "Notes"), "", 'type="text" maxlength="300"')}`,
    async (bd) => { await postJson("/api/itam/return", { key: a.key, ...typed(bd) }); await done(); });

  const HOW = () => ({ sold: t("itamSold", "Sold"), recycled: t("itamRecycled", "Recycled"), given_away: t("itamGiven", "Given away"), returned: t("itamSentBack", "Returned to the supplier"), lost: t("itamLost", "Lost or stolen"), destroyed: t("itamDestroyed", "Destroyed") });
  const dispose = (a, done) => form(`${t("itamDispose", "Dispose of it")}: ${a.name}`, "trash", `
    ${pair(field(t("itamHow", "How"), `<select data-f="how">${options(HOW(), a.disposal?.how || "recycled")}</select>`), date("at", t("ispUptimeColDate", "Date"), a.disposal?.at || today()))}
    ${input("note", t("commonProbeNotes", "Notes"), a.disposal?.note, 'type="text" maxlength="300"')}`,
    async (bd) => { await postJson("/api/itam/dispose", { key: a.key, ...typed(bd) }); await done(); });

  const years = (now, done) => form(t("itamYears", "Years of use"), "sliders", `<p class="hint" style="margin:0">${esc(t("itamYearsHint", "Z9 takes an equal part off the price every month, until nothing is left after this many years. It counts for all equipment without a number of its own."))}</p>
    ${number("years", t("itamYears", "Years of use"), now, 'min="1" max="50" step="any"')}`,
    async (bd) => { await postJson("/api/itam/options", typed(bd)); await done(); }, undefined, "420px");

  window.Z9ItamForms = { purchase, handOut, takeBack, dispose, years, HOW, who, money, today, input, date, number, pair, typed, customers, people, person };
})();
