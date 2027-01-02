/* Z9 Control Center — ITAM: the card on the page of an item in the CMDB with its purchase, its value, and who has it and had it. */
(() => {
  "use strict";

  const { t, esc, ico, press } = window.Z9Core;
  const Forms = window.Z9ItamForms;
  const day = (x) => window.Z9I18n.formatDate(x) || x || "";

  function html(a) {
    const out = a.stage === "disposed";
    const btn = (id, icon, word) => `<button type="button" class="btn xs z9-edit-itam" data-itam="${id}">${ico(icon, 12)} ${esc(word)}</button>`;
    const rows = [
      [t("itamPrice", "Price"), a.price ? Forms.money(a.price, a) : ""], [t("itamValue", "Value today"), a.value === null || a.value === undefined ? "" : Forms.money(a.value, a)],
      [t("itamYears", "Years of use"), a.price && !out ? a.yearsOfUse : ""], [t("itamSupplier", "Supplier"), a.supplier], [t("itamInvoice", "Invoice number"), a.invoice],
      [t("itamHolder", "Who has it"), a.holder ? [Forms.who(a.holder), day(a.holder.from)].join(" · ") : ""], [t("itamDue", "Due back"), day(a.holder?.due)],
      [t("cmdbStDisposed", "Disposed of"), a.disposal && out ? [Forms.HOW()[a.disposal.how], day(a.disposal.at), a.disposal.note].filter(Boolean).join(" · ") : ""],
    ].filter(([, v]) => v);
    return `<section class="settings-card z9-in-itam" style="margin:0;gap:8px"><h3 style="margin:0;display:flex;gap:6px;align-items:center;font-size:14px">${ico("briefcase", 15)} <span style="flex:1">${esc(t("itamCard", "Purchase and handover"))}</span>${btn("purchase", "edit", t("commonRoleEdit", "Edit"))}</h3>
      ${rows.length ? `<div class="kv-box" data-i18n-skip>${rows.map(([k, v]) => `<div class="kv-row"><span>${esc(k)}</span><span style="overflow-wrap:anywhere">${esc(v)}</span></div>`).join("")}</div>` : `<div class="hint" style="margin:0">${esc(t("cmdbEmpty", "Nothing written yet."))}</div>`}
      <div style="display:flex;gap:6px;flex-wrap:wrap">${out ? "" : btn("handOut", "user", t("itamHandOut", "Hand out"))}${a.holder ? btn("takeBack", "arrowLeft", t("itamTakeBack", "Take back")) : ""}${btn("dispose", "trash", t("itamDispose", "Dispose of it"))}</div>
      ${a.loans?.length ? `<table class="v24-table"><thead><tr><th>${esc(t("itamHolder", "Who has it"))}</th><th>${esc(t("itamSince", "Since"))}</th><th>${esc(t("itamBack", "Returned"))}</th></tr></thead><tbody data-i18n-skip>${a.loans.slice().reverse().map((x) => `<tr><td>${esc(Forms.who(x))}${x.note ? `<div class="hint" style="margin:0">${esc(x.note)}</div>` : ""}</td><td style="white-space:nowrap">${esc(day(x.from))}</td><td style="white-space:nowrap">${esc(day(x.to) || "—")}</td></tr>`).join("")}</tbody></table>` : ""}</section>`;
  }

  const bind = (box, a, again) => box.querySelectorAll("[data-itam]").forEach((b) => press(b, () => Forms[b.dataset.itam](a, again)));

  window.Z9ItamCard = { html, bind };
})();
