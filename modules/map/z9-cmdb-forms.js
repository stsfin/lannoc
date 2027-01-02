/* Z9 Control Center — The windows that write into the CMDB: an item of one's own, types, who is responsible and the stage, and specifications or
 * configuration with their links. */
(() => {
  "use strict";

  const { t, esc, ico, press, postJson, toast, askDelete } = window.Z9Core;
  const Kinds = window.Z9CmdbKinds, Pick = window.Z9CmdbPick;
  const Store = window.Z9RmmStore;
  const ICONS = ["box", "briefcase", "building", "users", "user", "key", "lock", "shield", "book", "fileText", "tag", "phoneOutgoing", "camera", "printer", "cpu", "hardDrive", "layers", "code", "globe", "cloud", "radio", "battery", "wrench", "home"];

  const field = (label, html) => `<label style="display:flex;flex-direction:column;gap:4px;font-size:12px"><span>${esc(label)}</span>${html}</label>`;
  const options = (all, current, none) => (none === undefined ? "" : `<option value="">${esc(none)}</option>`)
    + Object.entries(all).map(([v, name]) => `<option value="${esc(v)}" ${v === current ? "selected" : ""}>${esc(name)}</option>`).join("");
  const suggest = (id, words) => `<datalist id="${id}">${[...new Set(words.filter(Boolean))].map((x) => `<option value="${esc(x)}"></option>`).join("")}</datalist>`;

  // A window with Cancel and Save. save gets the window; it stays open when that fails.
  function form(title, icon, body, save, mount = () => {}, maxWidth = "560px") {
    window.Z9UI.openModal({
      title, icon, maxWidth, closeOnBackdrop: false,
      bodyHtml: `<div style="display:flex;flex-direction:column;gap:12px">${body}</div>`,
      footerHtml: `<button type="button" class="btn xs" data-no>${esc(t("cancelBtn", "Cancel"))}</button><button type="button" class="btn xs primary" data-yes>${esc(t("commonSave", "Save"))}</button>`,
      onMount: (bd, close) => {
        bd.querySelector("[data-no]").addEventListener("click", close);
        press(bd.querySelector("[data-yes]"), async () => {
          await save(bd);
          toast(t("commonSaved", "Saved"), "ok");
          close();
        });
        mount(bd);
        setTimeout(() => bd.querySelector("input,select,textarea")?.focus(), 20);
      },
    });
  }

  // i: the item, or only {kind} for a new one. done gets its key.
  async function item(i, done) {
    if (!Store.S.customers.length) await Store.refreshRmmCoreCache().catch(() => {});
    const onlyEquipment = window.Z9PageRights().cmdb !== "write"; // what somebody with ITAM may make, as in z9_itam_assets.py
    const names = Object.fromEntries(Object.entries(Kinds.made()).filter(([id]) => !onlyEquipment || !["os", "application", "database", "service", "cloud", "saas"].includes(id)).map(([id, [, name]]) => [id, name]));
    const sites = (id) => suggest("cmdb-sites", Store.S.customers.find((c) => c.id === id)?.sites || []);
    form(i.key ? t("commonRoleEdit", "Edit") : t("cmdbNew", "New item"), "database", `
      ${field(t("colType", "Type"), `<select data-f="type">${options(names, i.kind)}</select>`)}
      ${field(t("commonAppsColName", "Name"), `<input type="text" data-f="name" maxlength="120" value="${esc(i.name || "")}" />`)}
      ${field(t("commonCustomer", "Customer"), `<select data-f="customerId">${Store.custOptions(i.customerId || (i.key ? "" : Store.S.custFilter || ""))}</select>`)}
      ${field(t("epOverLocation", "Location"), `<input type="text" data-f="site" maxlength="120" list="cmdb-sites" value="${esc(i.site || "")}" />`)}<span data-sites></span>`, async (bd) => {
      const typed = Object.fromEntries([...bd.querySelectorAll("[data-f]")].map((el) => [el.dataset.f, el.value]));
      await done((await postJson("/api/cmdb/item/save", { id: i.ownItem || "", ...typed })).key);
    }, (bd) => {
      const customer = bd.querySelector('[data-f="customerId"]');
      const show = () => { bd.querySelector("[data-sites]").innerHTML = sites(customer.value); };
      customer.addEventListener("change", show);
      show();
    });
  }

  // who: names that stand on other items, as suggestions.
  async function responsible(i, notes, items, done) {
    const people = (await window.Z9People.load()).filter((p) => p.active).map((p) => window.Z9People.shownName(p, p.username));
    const word = (name, label, list) => field(label, `<input type="text" data-f="${name}" maxlength="120" list="${list}" value="${esc(i[name])}" />`);
    form(t("cmdbResponsible", "Responsibility and lifecycle"), "user", `
      <div style="display:grid;grid-template-columns:2fr 1fr;gap:12px">${field(t("cmdbStage", "Lifecycle stage"), `<select data-f="stage">${options(Kinds.STAGES(), i.stage, "—")}</select>`)}
        ${field(t("itamSince", "Since"), `<input type="date" data-f="stageAt" value="${esc(i.stageSince || "")}" />`)}</div>
      ${word("owner", t("cmdbOwner", "Owner"), "cmdb-people")}${word("technical", t("cmdbTechnical", "Technical contact"), "cmdb-people")}${word("team", t("cmdbTeam", "Team"), "cmdb-teams")}
      ${field(t("commonProbeNotes", "Notes"), `<textarea data-f="notes" rows="4" maxlength="4000">${esc(notes)}</textarea>`)}
      ${suggest("cmdb-people", [...people, ...items.flatMap((x) => [x.owner, x.technical])])}${suggest("cmdb-teams", items.map((x) => x.team))}`, async (bd) => {
      await postJson("/api/cmdb/item/details", { key: i.key, ...Object.fromEntries([...bd.querySelectorAll("[data-f]")].map((el) => [el.dataset.f, el.value])) });
      await done();
    }, (bd) => {
      const day = bd.querySelector('[data-f="stageAt"]'), now = new Date();
      bd.querySelector('[data-f="stage"]').addEventListener("change", (e) => { day.value = e.target.value === i.stage ? i.stageSince || "" : new Date(now - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10); });
    });
  }

  // name: "specs" or "config". starts: the names of lines to begin with.
  function facts(i, name, title, now, starts, done) {
    const rows = now.rows.length ? now.rows.map((r) => ({ ...r })) : [...starts.map((x) => ({ name: x, value: "" })), { name: "", value: "" }];
    const links = now.links.map((x) => ({ ...x }));
    const off = (what, n) => `<button type="button" class="btn xs" data-off="${what}" data-n="${n}" title="${esc(t("quarRelease", "Remove"))}" aria-label="${esc(t("quarRelease", "Remove"))}">${ico("close", 12, true)}</button>`;
    form(title, "sliders", `<div data-rows style="display:flex;flex-direction:column;gap:6px"></div>
      <button type="button" class="btn xs" data-add style="align-self:flex-start">${ico("plus", 12)} ${esc(t("cmdbRowAdd", "Add line"))}</button>
      <div data-links style="display:flex;flex-direction:column;gap:6px"></div>
      <div style="display:flex;gap:6px;flex-wrap:wrap"><button type="button" class="btn xs" data-article>${ico("book", 12)} ${esc(t("kbLinkArticle", "Link KB article"))}</button>
        <button type="button" class="btn xs" data-web>${ico("external", 12)} ${esc(t("cmdbWebAdd", "Add web address"))}</button></div>`, async (bd) => {
      await postJson("/api/cmdb/item/details", { key: i.key, [name]: { rows: rows.filter((r) => r.value.trim()), links: links.filter((x) => x.article || x.url.trim()) } });
      await done();
    }, (bd) => {
      const draw = () => {
        bd.querySelector("[data-rows]").innerHTML = rows.map((r, n) => `<div style="display:flex;gap:6px"><input type="text" data-row="${n}" data-k="name" maxlength="80" value="${esc(r.name)}" placeholder="${esc(t("commonAppsColName", "Name"))}" aria-label="${esc(t("commonAppsColName", "Name"))}" style="flex:2;min-width:0" />
          <input type="text" data-row="${n}" data-k="value" maxlength="1000" value="${esc(r.value)}" placeholder="${esc(t("flowBlkCfgValue", "Value"))}" aria-label="${esc(r.name || t("flowBlkCfgValue", "Value"))}" style="flex:3;min-width:0" />${off("row", n)}</div>`).join("");
        bd.querySelector("[data-links]").innerHTML = links.map((x, n) => `<div style="display:flex;gap:6px;align-items:center">${x.article
          ? `<span style="flex:1;display:inline-flex;gap:6px;align-items:center" data-i18n-skip>${ico("book", 13)} ${esc(x.title || t("cmdbArticleGone", "Article that is gone or that you may not see"))}</span>`
          : `<input type="text" data-link="${n}" data-k="title" maxlength="120" value="${esc(x.title)}" placeholder="${esc(t("commonAppsColName", "Name"))}" aria-label="${esc(t("commonAppsColName", "Name"))}" style="flex:2;min-width:0" />
            <input type="url" data-link="${n}" data-k="url" maxlength="800" value="${esc(x.url)}" placeholder="https://" aria-label="URL" style="flex:3;min-width:0" />`}${off("link", n)}</div>`).join("");
        bd.querySelectorAll("[data-row],[data-link]").forEach((el) => el.addEventListener("input", () => { (el.dataset.row ? rows[el.dataset.row] : links[el.dataset.link])[el.dataset.k] = el.value; }));
        bd.querySelectorAll("[data-off]").forEach((b) => b.addEventListener("click", () => { (b.dataset.off === "row" ? rows : links).splice(Number(b.dataset.n), 1); draw(); }));
      };
      const last = (sel) => { const all = bd.querySelectorAll(sel); all[all.length - 1]?.focus(); };
      bd.querySelector("[data-add]").addEventListener("click", () => { rows.push({ name: "", value: "" }); draw(); last('[data-row][data-k="name"]'); });
      bd.querySelector("[data-web]").addEventListener("click", () => { links.push({ title: "", url: "" }); draw(); last('[data-link][data-k="title"]'); });
      press(bd.querySelector("[data-article]"), () => Pick.article(i.customerId, (a) => { if (links.every((x) => x.article !== a.id)) links.push({ article: a.id, title: a.title }); draw(); }));
      draw();
    }, "680px");
  }

  function type(x, done) {
    form(x ? x.name : t("cmdbTypeNew", "New type"), "sliders", `
      ${field(t("commonAppsColName", "Name"), `<input type="text" data-f="name" maxlength="60" value="${esc(x?.name || "")}" />`)}
      <fieldset style="border:0;padding:0;margin:0;display:flex;flex-wrap:wrap;gap:4px;font-size:12px"><legend style="margin-bottom:4px">${esc(t("cmdbIcon", "Icon"))}</legend>
        ${ICONS.map((id) => `<label class="btn xs" style="cursor:pointer" title="${id}"><input type="radio" name="cmdb-icon" value="${id}" ${id === (x?.icon || "box") ? "checked" : ""} aria-label="${id}" />${ico(id, 16)}</label>`).join("")}</fieldset>
      ${field(t("cmdbTypeFields", "Specifications that a new item starts with, one per line"), `<textarea data-f="fields" rows="5">${esc((x?.fields || []).join("\n"))}</textarea>`)}`, async (bd) => {
      await postJson("/api/cmdb/type/save", {
        id: x?.id || "", name: bd.querySelector('[data-f="name"]').value, icon: bd.querySelector('[name="cmdb-icon"]:checked').value, fields: bd.querySelector('[data-f="fields"]').value.split("\n"),
      });
      await done();
    });
  }

  // The types that people made. count: how many items have a type.
  function types(count, done) {
    const again = async () => { await done(); close(); types(count, done); };
    let close = () => {};
    window.Z9UI.openModal({
      title: t("cmdbTypes", "Types of your own"), icon: "sliders", maxWidth: "520px",
      bodyHtml: `<div style="display:flex;flex-direction:column;gap:10px"><p class="hint" style="margin:0">${esc(t("cmdbTypesHint", "For what the ready-made types don't cover, for example vehicles, contracts or keys."))}</p>
        ${Kinds.types().map((x) => `<div style="display:flex;gap:8px;align-items:center"><span style="flex:1;display:inline-flex;gap:8px;align-items:center" data-i18n-skip>${ico(x.icon, 15)} <b>${esc(x.name)}</b> <span class="hint" style="margin:0">${count(x.id)}</span></span>
          <button type="button" class="btn xs" data-edit="${esc(x.id)}" aria-label="${esc(`${t("commonRoleEdit", "Edit")}: ${x.name}`)}">${ico("edit", 12)}</button>
          <button type="button" class="btn xs danger" data-del="${esc(x.id)}" aria-label="${esc(`${t("deleteBtn", "Delete")}: ${x.name}`)}">${ico("trash", 12)}</button></div>`).join("")}
        <button type="button" class="btn xs primary" data-new style="align-self:flex-start">${ico("plus", 12)} ${esc(t("cmdbTypeNew", "New type"))}</button></div>`,
      onMount: (bd, shut) => {
        close = shut;
        const find = (id) => Kinds.types().find((x) => x.id === id);
        bd.querySelector("[data-new]").addEventListener("click", () => type(null, again));
        bd.querySelectorAll("[data-edit]").forEach((b) => b.addEventListener("click", () => type(find(b.dataset.edit), again)));
        bd.querySelectorAll("[data-del]").forEach((b) => press(b, async () => {
          if (!(await askDelete(find(b.dataset.del).name))) return;
          await postJson("/api/cmdb/type/delete", { id: b.dataset.del });
          await again();
        }));
      },
    });
  }

  window.Z9CmdbForms = { item, responsible, facts, types, form, field, options, suggest }; // the last four also for ITAM
})();
