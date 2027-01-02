/* Z9 Control Center — The page of one item in the CMDB: what it is, what it is connected to, what depends on it, and its history. */
(() => {
  "use strict";

  const { t, esc, ico, press, postJson, toast, fetchJson } = window.Z9Core;
  const card = (icon, title, body) => `<section class="settings-card" style="margin:0;gap:8px"><h3 style="margin:0;display:flex;gap:6px;align-items:center;font-size:14px">${ico(icon, 15)} ${esc(title)}</h3>${body}</section>`;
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
    return rows.length ? `<div class="kv-box" data-i18n-skip>${rows.map(([k, v]) => `<div class="kv-row"><span>${esc(k)}</span><span>${esc(v)}</span></div>`).join("")}</div>`
      : "";
  }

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

  const depending = (rows) => (rows.length ? `<p class="hint" style="margin:0">${esc(t("cmdbDependsHint", "If it fails, these lose their connection or their power, as far as the map shows it."))}</p>
    <div style="display:flex;flex-wrap:wrap;gap:6px">${rows.map((x) => `<span style="display:inline-flex;gap:4px;align-items:center;color:${x.rel === "power" ? "var(--amber)" : "inherit"}">${ico(x.rel === "power" ? "power" : "network", 13)}${link(x.key, x.name)}</span>`).join("")}</div>`
    : `<div class="hint">${esc(t("cmdbDependsNone", "Nothing on the map depends on it."))}</div>`);

  function history(rows) {
    const H = window.Z9DeviceHistory;
    return rows.length ? `<table class="v24-table"><tbody>${rows.map((e) => `<tr><td style="white-space:nowrap;width:1%">${esc(window.Z9I18n.formatDateTime(e.ts) || "")}</td>
      <td style="width:1%"><span class="v24-pill" style="white-space:nowrap">${esc(H.label(e.field))}</span></td><td data-i18n-skip>${esc(H.detail(e))}${e.by ? ` <span class="hint">· ${esc(e.by)}</span>` : ""}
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
    const i = d.item, kind = window.Z9CmdbList.KINDS()[i.kind];
    box.innerHTML = `<div style="display:flex;flex-direction:column;gap:12px">
      <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center">
        <button type="button" class="btn xs" data-back>${ico("arrowLeft", 13)} ${esc(t("cmdbAll", "All items"))}</button>
        <h2 style="margin:0;font-size:18px;display:inline-flex;gap:8px;align-items:center;overflow-wrap:anywhere" data-i18n-skip>${ico(kind[0], 18)} ${esc(i.name)}</h2>${window.Z9CmdbList.isOnline(i.online)}
        <span style="margin-inline-start:auto;display:inline-flex;gap:6px;flex-wrap:wrap">
          ${i.nodeId ? `<button type="button" class="btn xs" data-map>${ico("map", 13)} ${esc(t("epPageShowOnMap", "Show on Map"))}</button>` : ""}
          ${i.agentId ? `<button type="button" class="btn xs" data-agent>${ico("monitor", 13)} ${esc(t("commonRmmColEndpoint", "Endpoint"))}</button>` : ""}
          ${i.kind === "cable" ? `<button type="button" class="btn xs primary" data-cable>${ico("edit", 13)} ${esc(t("commonRoleEdit", "Edit"))}</button>` : ""}</span>
      </div>
      ${i.faults.length ? `<div role="status" style="border:1px solid var(--amber);border-radius:10px;padding:8px 12px;color:var(--amber);font-size:12.5px" data-i18n-skip>${i.faults.map((f) => `<div style="display:flex;gap:6px;align-items:center">${ico("alert", 14)} ${esc(window.Z9CmdbList.faultText(f))}</div>`).join("")}</div>` : ""}
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,380px),1fr));gap:12px;align-items:start">
        <div style="display:flex;flex-direction:column;gap:12px">${card("info", t("probePageDetails", "Details"), `<div style="display:flex;gap:12px;align-items:flex-start;flex-wrap:wrap">
          <div style="flex:1;min-width:220px;display:flex;flex-direction:column;gap:8px"><div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap"><code style="font-size:14px;font-weight:700;user-select:all" data-i18n-skip>${esc(i.id)}</code>
            ${i.ownId ? "" : `<span class="badge">${esc(t("cmdbAutoId", "Automatic ID"))}</span>`}${i.kind === "cable" ? "" : `<button type="button" class="btn xs" data-id aria-label="${esc(t("commonRoleEdit", "Edit"))}" title="${esc(t("commonRoleEdit", "Edit"))}">${ico("edit", 12)}</button>`}</div>${facts(i)}</div>
          <a href="${esc(d.link)}" title="${esc(location.origin + d.link)}" style="background:#fff;padding:6px;border-radius:8px;line-height:0">${d.qr}</a></div>`)}
        ${card("alert", t("cmdbDepends", "What depends on it"), depending(d.depends))}</div>
        ${card("link", t("hueConnected", "Connected to").replace(/\s*:$/, ""), connected(d.connections))}
      </div>
      ${card("clock", t("cmdbHistory", "History"), history(d.history))}</div>`;
    const on = (sel, run) => box.querySelectorAll(sel).forEach((el) => el.addEventListener("click", () => run(el)));
    const leave = () => document.getElementById("z9-cmdb-window")?.remove();
    on("[data-back]", () => goTo(""));
    on("[data-goto]", (b) => goTo(b.dataset.goto));
    on("[data-map]", () => { leave(); window.Z9Jump.toDevice(i.nodeId); });
    on("[data-agent]", () => { leave(); window.Z9RmmConsole?.openAgent(i.agentId); });
    on("[data-ticket]", (b) => { leave(); window.Z9TicketLink.go(b.dataset.ticket); });
    press(box.querySelector("[data-id]"), () => changeId(i, again));
    press(box.querySelector("[data-cable]"), async () => {
      const { rows } = await fetchJson("/api/v39/port-matrix");
      const c = rows.find((r) => (i.cable.linkId ? r.linkId === i.cable.linkId : r.bookId === i.cable.bookId));
      if (c) window.Z9CableForm.open(c, rows, again);
    });
  }

  window.Z9CmdbItem = { draw };
})();
