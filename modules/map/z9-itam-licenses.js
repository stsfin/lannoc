/* Z9 Control Center — ITAM: software licenses. How many were bought, until when, who has one, and where the program was found. */
(() => {
  "use strict";

  const { t, esc, ico, press, fetchJson, postJson, askDelete } = window.Z9Core;
  const Forms = window.Z9ItamForms, Store = window.Z9RmmStore;
  const day = (x) => window.Z9I18n.formatDate(x) || x || "";
  const PERIODS = () => ({ once: t("itamOnce", "Once"), month: t("itamMonth", "Per month"), year: t("itamYear", "Per year") });
  const ends = (x) => (x.until ? `<span class="v24-pill ${x.daysLeft < 0 ? "err" : x.daysLeft <= 30 ? "warn" : "ok"}">${esc(day(x.until))}</span>` : "—");
  const used = (x) => `<span class="v24-pill ${x.over ? "err" : "ok"}">${x.used}${x.seats ? ` / ${x.seats}` : ""}</span>${x.over ? ` <span style="color:var(--red);font-size:12px">${esc(t("itamOver", "{n} too many", { n: x.over }))}</span>` : ""}`;

  async function edit(x, programs, done) {
    await Forms.customers();
    const { input, date, number, pair } = Forms, { form, field, options, suggest } = window.Z9CmdbForms;
    form(x.id ? x.name : t("itamLicNew", "New license"), "key", `
      ${pair(input("name", t("commonAppsColName", "Name"), x.name), input("vendor", t("mobDevVendor", "Vendor"), x.vendor, 'type="text" maxlength="80"'))}
      ${pair(number("seats", t("itamSeats", "Number bought (0: unlimited)"), x.seats ?? "", 'min="0" step="1"'), date("until", t("itamUntil", "Valid until"), x.until))}
      ${pair(number("price", `${t("itamPrice", "Price")} (${window.Z9Currency.code})`, x.price || ""), field(t("itamPeriod", "Paid"), `<select data-f="period">${options(PERIODS(), x.period || "year")}</select>`))}
      ${pair(field(t("commonCustomer", "Customer"), `<select data-f="customerId">${Store.custOptions(x.customerId || "")}</select>`), input("supplier", t("itamSupplier", "Supplier"), x.supplier))}
      ${field(t("itamPrograms", "Programs it is for, one per line. * stands for any text."), `<textarea data-programs rows="3">${esc((x.programs || []).join("\n"))}</textarea>`)}
      ${field(t("itamProgAdd", "Add a program that Z9 found on the endpoints"), '<input type="text" data-program list="itam-programs" autocomplete="off" />')}${suggest("itam-programs", programs)}
      ${field(t("commonProbeNotes", "Notes"), `<textarea data-f="notes" rows="3" maxlength="4000">${esc(x.notes || "")}</textarea>`)}`,
    async (bd) => {
      await postJson("/api/itam/licenses/save", { id: x.id || "", ...Forms.typed(bd), programs: bd.querySelector("[data-programs]").value.split("\n") });
      await done();
    }, (bd) => {
      const add = bd.querySelector("[data-program]"), list = bd.querySelector("[data-programs]");
      add.addEventListener("change", () => { if (add.value.trim()) list.value = [...list.value.split("\n").filter((l) => l.trim()), add.value.trim()].join("\n"); add.value = ""; });
    });
  }

  // Who has one, and where the program is installed. again draws the list behind the window and gives the license as it is now.
  async function open(x, again) {
    const suggestions = await Forms.people();
    window.Z9UI.openModal({
      title: x.name, icon: "key", maxWidth: "640px", bodyHtml: "<div data-body></div>",
      onMount: (bd) => {
        const body = bd.querySelector("[data-body]");
        const draw = (now) => {
          const change = async (more) => { await postJson("/api/itam/licenses/holder", { id: now.id, ...more }); const fresh = await again(now.id); if (fresh) draw(fresh); };
          body.innerHTML = `<div style="display:flex;flex-direction:column;gap:12px"><div>${used(now)} ${now.until ? `· ${esc(t("itamUntil", "Valid until"))} ${ends(now)}` : ""}</div>${now.notes ? `<div style="white-space:pre-wrap" data-i18n-skip>${esc(now.notes)}</div>` : ""}
            <h4 style="margin:0">${esc(t("itamHas", "Who has one"))} (${now.holders.length})</h4>
            ${now.holders.length ? `<table class="v24-table"><tbody data-i18n-skip>${now.holders.map((h) => `<tr><td style="width:22px">${ico(h.key ? "monitor" : "user", 13)}</td><td>${esc(h.name)}</td><td style="white-space:nowrap">${esc(day(h.since))}</td><td style="width:1%"><button type="button" class="btn xs z9-edit-itam" data-off="${esc(h.id)}" title="${esc(t("quarRelease", "Remove"))}" aria-label="${esc(`${t("quarRelease", "Remove")}: ${h.name}`)}">${ico("close", 11, true)}</button></td></tr>`).join("")}</tbody></table>` : `<div class="hint" style="margin:0">${esc(t("cmdbEmpty", "Nothing written yet."))}</div>`}
            <div class="z9-edit-itam" style="display:flex;gap:6px;flex-wrap:wrap"><input type="text" data-person maxlength="120" list="itam-people" autocomplete="off" placeholder="${esc(t("itamPerson", "Person"))}" aria-label="${esc(t("itamPerson", "Person"))}" style="flex:1;min-width:160px" />${suggestions}
              <button type="button" class="btn xs primary" data-give>${ico("plus", 12)} ${esc(t("itamHandOut", "Hand out"))}</button><button type="button" class="btn xs" data-item>${ico("monitor", 12)} ${esc(t("itamGiveItem", "To a device"))}</button></div>
            <h4 style="margin:0">${esc(t("itamFound", "Found on these endpoints"))} (${now.foundCount})</h4>
            ${now.found.length ? `<div style="max-height:30vh;overflow:auto"><table class="v24-table"><tbody data-i18n-skip>${now.found.map((f) => `<tr><td>${esc(f.name)}</td><td class="hint">${esc(f.program)}</td></tr>`).join("")}</tbody></table></div>${now.foundCount > now.found.length ? `<div class="hint">${esc(t("listMore", "+{n} more", { n: now.foundCount - now.found.length }))}</div>` : ""}` : `<div class="hint" style="margin:0">${esc(t("navNothing", "Nothing found."))}</div>`}</div>`;
          press(body.querySelector("[data-give]"), () => change({ person: body.querySelector("[data-person]").value }));
          press(body.querySelector("[data-item]"), () => window.Z9CmdbPick.item(t("itamGiveItem", "To a device"), (i) => !["cable", "rack"].includes(i.kind) && now.holders.every((h) => h.key !== i.key), (i) => change({ key: i.key })));
          body.querySelectorAll("[data-off]").forEach((b) => press(b, () => change({ off: b.dataset.off })));
        };
        draw(x);
      },
    });
  }

  async function render(box, again) {
    const d = await fetchJson("/api/itam/licenses");
    await Forms.customers();
    const customer = (id) => Store.S.customers.find((c) => c.id === id)?.name || "";
    const rows = d.licenses.slice().sort((a, b) => a.name.localeCompare(b.name));
    const icon = (what, x, sign, word, more = "") => `<button type="button" class="btn xs ${more}" data-do="${what}" data-id="${esc(x.id)}" title="${esc(word)}" aria-label="${esc(`${word}: ${x.name}`)}">${ico(sign, 12)}</button>`;
    box.innerHTML = `<div style="display:flex;flex-direction:column;gap:12px"><p class="hint" style="margin:0">${esc(t("itamLicHint", "How many you bought, until when, and who has one. Z9 compares that with the programs on the endpoints, and warns before a license ends and when more are in use than you bought."))}</p>
      <button type="button" class="btn xs primary z9-edit-itam" data-new style="align-self:flex-start">${ico("plus", 13)} ${esc(t("itamLicNew", "New license"))}</button>
      ${rows.length ? `<div class="table-card" style="overflow-x:auto;margin:0"><table class="inv-table"><thead><tr>${[t("commonAppsColName", "Name"), t("commonCustomer", "Customer"), t("itamUsed", "In use"), t("itamUntil", "Valid until"), t("itamPrice", "Price"), t("itamSupplier", "Supplier"), ""].map((x) => `<th>${esc(x)}</th>`).join("")}</tr></thead>
        <tbody>${rows.map((x) => `<tr><td data-i18n-skip><button type="button" data-do="open" data-id="${esc(x.id)}" style="all:unset;cursor:pointer;font-weight:600">${esc(x.name)}</button>${x.vendor ? `<div class="hint" style="margin:0">${esc(x.vendor)}</div>` : ""}</td><td data-i18n-skip>${esc(customer(x.customerId) || "—")}</td><td style="white-space:nowrap">${used(x)}</td><td style="white-space:nowrap">${ends(x)}</td>
          <td style="white-space:nowrap">${x.price ? `${esc(Forms.money(x.price, d))}<div class="hint" style="margin:0">${esc(PERIODS()[x.period])}</div>` : "—"}</td><td data-i18n-skip>${esc(x.supplier || "—")}</td>
          <td style="white-space:nowrap;text-align:end">${icon("open", x, "users", t("itamHas", "Who has one"))} ${icon("edit", x, "edit", t("commonRoleEdit", "Edit"), "z9-edit-itam")} ${icon("del", x, "trash", t("deleteBtn", "Delete"), "danger z9-edit-itam")}</td></tr>`).join("")}</tbody></table></div>` : `<div class="hint">${esc(t("cmdbEmpty", "Nothing written yet."))}</div>`}</div>`;
    const fresh = async (id) => { again(); return (await fetchJson("/api/itam/licenses")).licenses.find((x) => x.id === id); };
    const run = {
      open: (x) => open(x, fresh), edit: (x) => edit(x, d.programs, again),
      del: async (x) => { if (await askDelete(x.name)) { await postJson("/api/itam/licenses/delete", { id: x.id }); await again(); } },
    };
    press(box.querySelector("[data-new]"), () => edit({}, d.programs, again));
    box.querySelectorAll("[data-do]").forEach((b) => press(b, () => run[b.dataset.do](rows.find((x) => x.id === b.dataset.id))));
  }

  window.Z9ItamLicenses = { render };
})();
