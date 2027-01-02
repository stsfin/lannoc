/* Z9 Control Center — The page of one item in the CMDB: what it is, who is responsible, its specifications and configuration, what it needs, what
 * depends on it, its tickets and incidents, and its history. */
(() => {
  "use strict";

  const { t, esc, ico, press, postJson, toast, fetchJson, askDelete, serverText } = window.Z9Core;
  const Kinds = window.Z9CmdbKinds;
  // button: the name of the button on the right of the title, with the word and the icon on it.
  const card = (icon, title, body, button, word = t("commonRoleEdit", "Edit"), sign = "edit") => `<section class="settings-card" style="margin:0;gap:8px"><h3 style="margin:0;display:flex;gap:6px;align-items:center;font-size:14px">${ico(icon, 15)} <span style="flex:1">${esc(title)}</span>${
    button ? `<button type="button" class="btn xs ${button === "ticket" ? "z9-elsewhere" : "z9-edit-cmdb"}" data-do="${button}" aria-label="${esc(`${word}: ${title}`)}">${ico(sign, 12)} ${esc(word)}</button>` : ""}</h3>${body}</section>`;
  const box2 = (rows) => `<div class="kv-box" data-i18n-skip>${rows.map(([k, v]) => `<div class="kv-row"><span>${esc(k)}</span><span style="white-space:pre-wrap;overflow-wrap:anywhere">${esc(v)}</span></div>`).join("")}</div>`;
  const empty = () => `<div class="hint" style="margin:0">${esc(t("cmdbEmpty", "Nothing written yet."))}</div>`;
  const link = (key, name) => (key ? `<button type="button" class="btn xs" data-goto="${esc(key)}" data-i18n-skip>${esc(name)}</button>` : `<span data-i18n-skip>${esc(name)}</span>`);

  function facts(i) {
    const c = i.cable || {};
    const day = (x) => (x ? window.Z9I18n.formatDate(x) || x : "");
    const rows = [
      [t("mobDevVendor", "Vendor"), i.vendor], [t("epOverModel", "Model"), i.model], [t("epOverSerial", "Serial number"), i.serial],
      [t("commonIp", "IP address"), (i.ips || []).join(", ")], ["MAC", (i.macs || []).join(", ")], [t("commonRmmColEndpoint", "Endpoint"), i.hostname], [t("epOverOs", "Operating system"), i.os],
      [t("epOverLocation", "Location"), i.place], [t("commonCustomer", "Customer"), i.customer], [t("assetBought", "Purchase date"), day(i.purchaseDate)], [t("assetWarranty", "Warranty ends"), day(i.warrantyEnd)],
      [t("epOverUpcColType", "Type"), c.cableType || c.label || c.type], [t("cableWallJackLbl", "Wall Jack"), c.wallJack], [t("cablePatchPanelLbl", "Patch Panel"), c.patchPort ? `${c.patchPanel} / ${c.patchPort}` : ""],
      [t("cpColor", "Color"), c.color], ["VLAN", c.vlan], [t("commonProbeNotes", "Notes"), c.note],
    ].filter(([, v]) => v);
    return rows.length ? box2(rows) : "";
  }

  function people(i, notes) {
    const rows = [[t("cmdbStage", "Lifecycle stage"), [Kinds.STAGES()[i.stage], i.stageSince && (window.Z9I18n.formatDate(i.stageSince) || i.stageSince)].filter(Boolean).join(" · ")], [t("cmdbOwner", "Owner"), i.owner], [t("cmdbTechnical", "Technical contact"), i.technical], [t("cmdbTeam", "Team"), i.team], [t("commonProbeNotes", "Notes"), notes]].filter(([, v]) => v);
    return rows.length ? box2(rows) : empty();
  }

  // Specifications or configuration: the lines, and the links to articles and web addresses.
  const written = (f) => (f.rows.length || f.links.length ? (f.rows.length ? box2(f.rows.map((r) => [r.name, r.value])) : "")
    + (f.links.length ? `<div style="display:flex;flex-wrap:wrap;gap:6px" data-i18n-skip>${f.links.map((x) => (x.article
      ? (x.title ? `<button type="button" class="btn xs" data-article="${esc(x.article)}">${ico("book", 12)} ${esc(x.title)}</button>` : `<span class="hint" style="margin:0">${esc(t("cmdbArticleGone", "Article that is gone or that you may not see"))}</span>`)
      : `<a class="btn xs" href="${esc(x.url)}" target="_blank" rel="noopener noreferrer" title="${esc(x.url)}">${ico("external", 12)} ${esc(x.title || x.url)}</a>`)).join("")}</div>` : "") : empty());

  const RELS = () => ({ runs_on: t("cmdbRunsOn", "Runs on"), uses: t("cmdbUses", "Uses") });
  function needs(d) {
    const rows = d.details.needs.map((x) => `<tr><td style="width:1%;white-space:nowrap"><span class="hint" style="margin:0">${esc(RELS()[x.rel])}</span></td><td>${link(x.key, x.name)}</td><td data-i18n-skip>${esc(x.about)}</td>
      <td style="width:1%"><button type="button" class="btn xs z9-edit-cmdb" data-unneed="${esc(x.key)}" title="${esc(t("quarRelease", "Remove"))}" aria-label="${esc(`${t("quarRelease", "Remove")}: ${x.name}`)}">${ico("close", 11, true)}</button></td></tr>`);
    return rows.length ? `<table class="v24-table"><tbody>${rows.join("")}</tbody></table>` : empty();
  }

  const tickets = (d) => (d.tickets.length || d.incidents.length ? `<div style="display:flex;flex-direction:column;gap:5px" data-i18n-skip>${d.incidents.slice(0, 10).map((x) => `<button type="button" class="btn xs" data-incidents style="text-align:start;justify-content:flex-start;white-space:normal;${x.status === "resolved" ? "opacity:.7" : ""}">${ico("alert", 12)} <span style="flex:1">${esc(serverText(x.titleKey, x.title, x.titleParams))}</span><span>${esc(window.Z9I18n.formatDate(x.startedAt) || "")}</span></button>`).join("")}
    ${d.tickets.slice(0, 15).map((x) => `<button type="button" class="btn xs" data-ticket="${esc(x.id)}" style="text-align:start;justify-content:flex-start;white-space:normal;${["resolved", "closed"].includes(x.status) ? "opacity:.7" : ""}">${ico("ticket", 12)} <span style="flex:1">${esc(x.title)}</span><span>${esc(window.Z9I18n.formatDate(x.at) || "")}</span></button>`).join("")}</div>`
    : `<div class="hint" style="margin:0">${esc(t("navNothing", "Nothing found."))}</div>`);

  // Asks for the item that this one needs, and how.
  const addNeed = (i, d, again) => window.Z9CmdbPick.item(t("cmdbNeedAdd", "Add dependency"), (x) => x.key !== i.key && x.kind !== "cable" && d.details.needs.every((n) => n.key !== x.key), async (x, win) => {
    await postJson("/api/cmdb/item/need", { key: i.key, other: x.key, rel: win.querySelector("[data-rel]").value });
    await again();
  }, `<div style="display:flex;gap:8px;align-items:center" data-i18n-skip><b>${esc(i.name)}</b><select data-rel aria-label="${esc(t("cmdbNeeds", "What it needs"))}">${Object.entries(RELS()).map(([v, name]) => `<option value="${v}">${esc(name)}</option>`).join("")}</select></div>`);

  const REL = () => ({
    cable: ["ethernetPort", ""], end: ["ethernetPort", ""], link: ["link", ""], mounted: ["server", ""],
    rack: ["server", t("cmdbInRack", "In the rack")], fed_by: ["power", t("cmdbFedBy", "Gets its power from")],
  });
  const connected = (rows) => (rows.length ? `<table class="v24-table"><tbody>${rows.map((x) => {
    const [icon, word] = REL()[x.rel];
    return `<tr><td style="width:22px">${ico(icon, 14)}</td><td>${word ? `<span class="hint">${esc(word)}</span> ` : ""}${link(x.key, x.name)}</td>
      <td style="white-space:nowrap" data-i18n-skip>${esc([x.about, x.rel === "link" && x.type].filter(Boolean).join(" · "))}${x.rear ? ` · ${esc(t("rackDesRearOpt", "Rear"))}` : ""}</td>
      <td>${x.cable ? `<button type="button" class="btn xs" data-goto="${esc(x.cable.key)}" title="${esc(t("cableIdLbl", "Cable ID"))}"><code>${esc(x.cable.id)}</code></button>` : ""}</td></tr>`;
  }).join("")}</tbody></table>` : `<div class="hint">${esc(t("navNothing", "Nothing found."))}</div>`);

  const depending = (rows) => (rows.length ? `<p class="hint" style="margin:0">${esc(t("cmdbDependsHint", "If it fails, these fail too: because the map shows it, or because somebody wrote down that they need it."))}</p>
    <div style="display:flex;flex-wrap:wrap;gap:6px">${rows.map((x) => `<span style="display:inline-flex;gap:4px;align-items:center;color:${x.rel === "power" ? "var(--amber)" : "inherit"}" title="${esc(x.about ? `${t("cmdbNeeds", "What it needs")}: ${x.about}` : "")}">${ico({ power: "power", needs: "link" }[x.rel] || "network", 13)}${link(x.key, x.name)}</span>`).join("")}</div>`
    : `<div class="hint">${esc(t("cmdbDependsNone", "Nothing depends on it, as far as Z9 knows."))}</div>`);

  function history(rows) {
    const H = window.Z9DeviceHistory;
    return rows.length ? `<table class="v24-table"><tbody>${rows.map((e) => `<tr><td style="white-space:nowrap;width:1%">${esc(window.Z9I18n.formatDateTime(e.ts) || "")}</td>
      <td style="width:1%"><span class="v24-pill" style="white-space:nowrap">${esc(H.label(e.field))}</span></td><td data-i18n-skip>${esc(e.titleKey ? serverText(e.titleKey, e.to, e.titleParams) : H.detail(e))}${e.by ? ` <span class="hint">· ${esc(e.by)}</span>` : ""}
      ${e.ticket ? ` <button type="button" class="btn xs" data-ticket="${esc(e.ticket)}">${ico("ticket", 12)}</button>` : ""}</td></tr>`).join("")}</tbody></table>`
      : `<div class="hint">${esc(t("navNothing", "Nothing found."))}</div>`;
  }

  async function changeId(i, again) {
    const typed = await window.Z9UI.prompt(t("cmdbIdAsk", "ID of your own, for example the one on your label. Empty: the automatic one."), i.ownId ? i.id : "", { title: "ID" });
    if (typed === null || typed === undefined) return;
    await postJson("/api/cmdb/item/id", { key: i.key, id: typed });
    toast(t("commonSaved", "Saved"), "ok");
    await again();
  }

  function draw(box, d, goTo, again) {
    const i = d.item, kind = Kinds.of(i.kind);
    const R = window.Z9PageRights();
    const mayEdit = R.cmdb === "write" || (R.itam === "write" && Boolean(d.asset));
    const part = d.onlyAsset; // for somebody who has ITAM and not the CMDB
    const w = d.details || {};
    box.innerHTML = `<div style="display:flex;flex-direction:column;gap:12px">
      <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center">
        <button type="button" class="btn xs z9-in-cmdb" data-back>${ico("arrowLeft", 13)} ${esc(t("cmdbAll", "All items"))}</button>
        <h2 style="margin:0;font-size:18px;display:inline-flex;gap:8px;align-items:center;overflow-wrap:anywhere" data-i18n-skip>${ico(kind[0], 18)} ${esc(i.name)}</h2>${window.Z9CmdbList.isOnline(i.online)}
        <span style="margin-inline-start:auto;display:inline-flex;gap:6px;flex-wrap:wrap">
          ${i.nodeId ? `<button type="button" class="btn xs z9-elsewhere" data-map>${ico("map", 13)} ${esc(t("epPageShowOnMap", "Show on Map"))}</button>` : ""}
          ${i.agentId ? `<button type="button" class="btn xs z9-elsewhere" data-agent>${ico("monitor", 13)} ${esc(t("commonRmmColEndpoint", "Endpoint"))}</button>` : ""}
          ${i.ownItem && mayEdit ? `<button type="button" class="btn xs" data-do="item">${ico("edit", 13)} ${esc(t("commonRoleEdit", "Edit"))}</button>` : ""}${(i.ownItem || i.kept) && mayEdit ? `<button type="button" class="btn xs danger" data-do="delete">${ico("trash", 13)} ${esc(t("deleteBtn", "Delete"))}</button>` : ""}
          ${i.kind === "cable" ? `<button type="button" class="btn xs primary z9-edit-server z9-elsewhere" data-cable>${ico("edit", 13)} ${esc(t("commonRoleEdit", "Edit"))}</button>` : ""}</span>
      </div>
      ${i.faults.length ? `<div role="status" style="border:1px solid var(--amber);border-radius:10px;padding:8px 12px;color:var(--amber);font-size:12.5px" data-i18n-skip>${i.faults.map((f) => `<div style="display:flex;gap:6px;align-items:center">${ico("alert", 14)} ${esc(window.Z9CmdbList.faultText(f))}${f.need ? ` <button type="button" class="btn xs z9-edit-cmdb" data-unneed="${esc(f.need)}">${esc(t("quarRelease", "Remove"))}</button>` : ""}</div>`).join("")}</div>` : ""}
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,380px),1fr));gap:12px;align-items:start">
        <div style="display:flex;flex-direction:column;gap:12px">${card("info", t("probePageDetails", "Details"), `<div style="display:flex;gap:12px;align-items:flex-start;flex-wrap:wrap">
          <div style="flex:1;min-width:220px;display:flex;flex-direction:column;gap:8px"><div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap"><code style="font-size:14px;font-weight:700;user-select:all" data-i18n-skip>${esc(i.id)}</code>
            ${i.ownId ? "" : `<span class="badge">${esc(t("cmdbAutoId", "Automatic ID"))}</span>`}${i.kind === "cable" || i.kept ? "" : `<button type="button" class="btn xs z9-edit-cmdb" data-id aria-label="${esc(t("commonRoleEdit", "Edit"))}" title="${esc(t("commonRoleEdit", "Edit"))}">${ico("edit", 12)}</button>`}</div>${facts(i)}</div>
          ${part ? "" : `<a href="${esc(d.link)}" aria-label="${esc(i.id)}" title="${esc(location.origin + d.link)}" style="background:#fff;padding:6px;border-radius:8px;line-height:0">${d.qr}</a>`}</div>`)}
        ${card("user", t("cmdbResponsible", "Responsibility and lifecycle"), people(i, w.notes), part ? "" : "people")}
        ${d.asset ? window.Z9ItamCard.html(d.asset) : ""}
        ${part ? "</div>" : `${card("cpu", t("cmdbSpecs", "Technical specifications"), written(w.specs), "specs")}
        ${card("sliders", t("navConfig", "Configuration"), written(w.config), "config")}</div>
        <div style="display:flex;flex-direction:column;gap:12px">${card("layers", t("cmdbNeeds", "What it needs"), needs(d), "need", t("cmdbNeedAdd", "Add dependency"), "plus")}
        ${card("alert", t("cmdbDepends", "What depends on it"), depending(d.depends))}
        ${d.connections.length || !(i.ownItem || i.kept) ? card("link", t("hueConnected", "Connected to").replace(/\s*:$/, ""), connected(d.connections)) : ""}
        <div class="z9-elsewhere">${card("ticket", t("cmdbTickets", "Tickets and incidents"), tickets(d), "ticket", t("mobNewTkt", "New ticket"), "plus")}</div>
        <div data-cmdb-secrets></div></div>`}
      </div>
      ${card("clock", t("cmdbHistory", "History"), history(d.history))}</div>`;
    const on = (sel, run) => box.querySelectorAll(sel).forEach((el) => el.addEventListener("click", () => run(el)));
    const leave = () => document.getElementById("z9-cmdb-window")?.remove();
    on("[data-back]", () => goTo(""));
    on("[data-goto]", (b) => goTo(b.dataset.goto));
    on("[data-map]", () => { leave(); window.Z9Jump.toDevice(i.nodeId); });
    on("[data-agent]", () => { leave(); window.Z9RmmConsole?.openAgent(i.agentId); });
    on("[data-ticket]", (b) => { leave(); window.Z9TicketLink.go(b.dataset.ticket); });
    on("[data-article]", (b) => { leave(); window.Z9Features.open("sidebar", () => window.Z9KbPage.openArticle(b.dataset.article)); });
    on("[data-incidents]", () => { leave(); document.getElementById("tab-audit").click(); });
    const Forms = window.Z9CmdbForms;
    const run = {
      item: () => Forms.item(i, again),
      delete: async () => {
        if (!(await askDelete(i.name))) return;
        await postJson("/api/cmdb/item/delete", { key: i.key });
        goTo("");
      },
      people: async () => Forms.responsible(i, w.notes, (await fetchJson("/api/cmdb/items")).items, again),
      specs: () => Forms.facts(i, "specs", t("cmdbSpecs", "Technical specifications"), w.specs, Kinds.fields(i.kind), again),
      config: () => Forms.facts(i, "config", t("navConfig", "Configuration"), w.config, [], again),
      need: () => addNeed(i, d, again),
      ticket: () => { leave(); window.Z9Features.open("sidebar", () => window.Z9TicketPage.newTicket({ customer_id: i.customerId || "", items: [{ key: i.key, name: i.name, customerId: i.customerId || "" }] })); },
    };
    box.querySelectorAll("[data-do]").forEach((b) => press(b, run[b.dataset.do]));
    box.querySelectorAll("[data-unneed]").forEach((b) => press(b, async () => { await postJson("/api/cmdb/item/need", { key: i.key, other: b.dataset.unneed, rel: "" }); await again(); }));
    if (d.asset) window.Z9ItamCard.bind(box, d.asset, again);
    window.Z9CmdbSecretsCard?.mount(box.querySelector("[data-cmdb-secrets]"), i, again);
    press(box.querySelector("[data-id]"), () => changeId(i, again));
    press(box.querySelector("[data-cable]"), async () => {
      const { rows } = await fetchJson("/api/v39/port-matrix");
      const c = rows.find((r) => (i.cable.linkId ? r.linkId === i.cable.linkId : r.bookId === i.cable.bookId));
      if (c) window.Z9CableForm.open(c, rows, again);
    });
  }

  window.Z9CmdbItem = { draw };
})();
